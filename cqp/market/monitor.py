"""Market monitor service (deterministic, no AI). Every minute: Kraken + Coinbase quotes, data-quality
checks, snapshots to Postgres, and a market state file for strategies and the risk gate. Hourly: regime
labels. Daily: point-in-time exchange listings and snapshot pruning.

Run:  python -m cqp.market.monitor   (container 'market'; see docker-compose.yml)
"""
from __future__ import annotations

import json
import logging
import os
import signal
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from cqp import db
from cqp.risk.statefile import write_state
from . import sources
from .quality import assess, blocking_flags
from .regime import VERSION, classify_series
from . import scout, universe_refresh

log = logging.getLogger("market-monitor")
UNIVERSE_FILE = Path(os.environ.get("CQP_UNIVERSE_FILE", "/app/config/universe.json"))
STATE_FILE = Path(os.environ.get("CQP_MARKET_STATE", "/risk_state/market.json"))
DYNAMIC_FILE = Path(os.environ.get("CQP_DYNAMIC_UNIVERSE", "/risk_state/universe.dynamic.json"))
PRIVATE_CONFIG = Path(os.environ.get("CQP_PRIVATE_CONFIG", "/app/user_data/config.private.json"))
REDDIT_CREDS = Path(os.environ.get("CQP_REDDIT_CREDS", "/run/cqp_scout/reddit.json"))
POLL_S, ALERT_AFTER_CYCLES, SNAPSHOT_RETENTION_DAYS = 60, 3, 35


class Monitor:
    def __init__(self, conn, universe: dict, notify=lambda text: None):
        self.conn, self.base_universe, self.notify = conn, universe, notify
        self.universe = universe
        self.pairs: dict[str, dict] = {}
        self.apply_universe()
        self.key_to_pair: dict[str, str] = {}
        self.minimums: dict[str, dict] = {}
        self.last_kraken_ok: float | None = None
        self.bad_cycles: dict[str, int] = {}
        self.alerted: set[str] = set()
        self.regime_cache: dict[str, dict] = {}
        self.last_regime_run = 0.0
        self.last_daily: date | None = None
        self.last_scout = 0.0

    # ----- universe (fixed base + monthly dynamic additions, decision D24) -----
    def apply_universe(self) -> None:
        pairs = {p["pair"]: p for p in self.base_universe["pairs"]}
        for c in universe_refresh.load_dynamic(DYNAMIC_FILE):
            pairs.setdefault(c["pair"], {k: c[k] for k in ("pair", "kraken", "coinbase", "group")})
        self.pairs = pairs

    def monthly_refresh_due(self) -> bool:
        try:
            updated = json.loads(DYNAMIC_FILE.read_text())["updated_at"][:7]
        except Exception:
            return True
        return updated != datetime.now(timezone.utc).strftime("%Y-%m")

    def monthly_refresh(self) -> dict:
        result = universe_refresh.refresh(self.base_universe, DYNAMIC_FILE, self.notify)
        self.apply_universe()
        self.refresh_kraken_pairs()
        self.last_regime_run = 0.0                          # label new coins at the next opportunity
        return result

    # ----- reference data -----
    def refresh_kraken_pairs(self, payload: dict | None = None) -> None:
        payload = payload or sources.kraken_get("AssetPairs")
        info = sources.parse_kraken_assetpairs(payload)
        alt_to_pair = {p["kraken"]: name for name, p in self.pairs.items()}
        self.key_to_pair = {k: alt_to_pair[v["altname"]] for k, v in info.items() if v["altname"] in alt_to_pair}
        self.minimums = {alt_to_pair[v["altname"]]: {"ordermin": v["ordermin"], "costmin": v["costmin"],
                                                      "status": v["status"]}
                         for v in info.values() if v["altname"] in alt_to_pair}
        self._record_listings("kraken", [(v["altname"], v["wsname"], v["status"], v["ordermin"], v["costmin"])
                                         for v in info.values()])

    def refresh_coinbase_listings(self, products: list[dict] | None = None) -> None:
        products = products if products is not None else sources.coinbase_products()
        self._record_listings("coinbase", [(p["id"], f"{p['base_currency']}/{p['quote_currency']}", p["status"],
                                            None, float(p.get("min_market_funds") or 0)) for p in products])

    def _record_listings(self, exchange: str, rows) -> None:
        today = datetime.now(timezone.utc).date()
        with self.conn.transaction():
            for symbol, display, status, ordermin, costmin in rows:
                base, _, quote = (display or "").partition("/")
                self.conn.execute(
                    """INSERT INTO asset_listings(exchange, symbol, base, quote, status, ordermin, costmin, first_seen, last_seen)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
                       ON CONFLICT (exchange, symbol) DO UPDATE SET status=EXCLUDED.status, ordermin=EXCLUDED.ordermin,
                       costmin=EXCLUDED.costmin, last_seen=EXCLUDED.last_seen""",
                    (exchange, symbol, base or None, quote or None, status, ordermin, costmin, today, today))

    # ----- every minute -----
    def fetch_quotes(self) -> tuple[dict, dict]:
        now = time.time()
        kr, cb = {}, {}
        try:
            alts = ",".join(p["kraken"] for p in self.pairs.values())
            kr = sources.parse_kraken_ticker(sources.kraken_get(f"Ticker?pair={alts}"), self.key_to_pair, now)
            if kr:
                self.last_kraken_ok = now
        except Exception as e:
            log.warning("kraken ticker failed: %s", e)
        for name, p in self.pairs.items():
            try:
                cb[name] = sources.coinbase_ticker(p["coinbase"], name)
            except Exception as e:
                log.info("coinbase %s failed: %s", p["coinbase"], e)
        return kr, cb

    def mid_1h_ago(self, pair: str, now: datetime) -> float | None:
        row = self.conn.execute(
            """SELECT (bid+ask)/2 FROM market_snapshots WHERE pair=%s AND source='kraken'
               AND ts BETWEEN %s AND %s ORDER BY ts DESC LIMIT 1""",
            (pair, now - timedelta(minutes=70), now - timedelta(minutes=55))).fetchone()
        return float(row[0]) if row else None

    def cycle(self, kr: dict, cb: dict, now: datetime | None = None) -> dict:
        now = now or datetime.now(timezone.utc)
        now_s = now.timestamp()
        with self.conn.transaction():
            for q in list(kr.values()) + list(cb.values()):
                self.conn.execute(
                    """INSERT INTO market_snapshots(ts, pair, source, bid, ask, last, volume_24h_usd)
                       VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                    (now, q.pair, q.source, q.bid, q.ask, q.last, q.volume_24h_usd))
        state_pairs = {}
        for name, p in self.pairs.items():
            q = assess(name, kr.get(name), cb.get(name), self.mid_1h_ago(name, now), now_s, self.last_kraken_ok)
            block = blocking_flags(q)
            self._track_quality(name, block, q)
            reg = self.regime_cache.get(name, {})
            state_pairs[name] = {
                "group": p["group"], "mid": q.mid, "spread_pct": q.spread_pct, "volume_24h_usd": q.volume_24h_usd,
                "data_age_s": q.data_age_s, "move_1h_pct": q.move_1h_pct, "deviation_pct": q.deviation_pct,
                "flags": q.flags, "blocking": block, "regime": reg.get("label", "UNKNOWN"),
                "high_vol": reg.get("high_vol", False), **self.minimums.get(name, {})}
        ref = self.universe.get("regime_reference", "BTC/USD")
        state = {"market_regime": self.regime_cache.get(ref, {"label": "UNKNOWN"}), "pairs": state_pairs,
                 "regime_version": VERSION}
        write_state(STATE_FILE, "market", "OK" if self.last_kraken_ok and now_s - self.last_kraken_ok < 300
                    else "STALE", "market monitor", state)
        return state

    def _track_quality(self, pair: str, block: list[str], q) -> None:
        if block:
            self.bad_cycles[pair] = self.bad_cycles.get(pair, 0) + 1
            if self.bad_cycles[pair] == 1:
                self.conn.execute("INSERT INTO data_quality_events(pair, flags, detail) VALUES (%s,%s,%s)",
                                  (pair, block, json.dumps({"deviation": q.deviation_pct, "age": q.data_age_s,
                                                            "move_1h": q.move_1h_pct})))
            if self.bad_cycles[pair] >= ALERT_AFTER_CYCLES and pair not in self.alerted:
                self.notify(f"⚠️ Market data problem · {pair}: {', '.join(block)}. New entries in {pair} are blocked "
                            f"until it clears.")
                self.alerted.add(pair)
        else:
            if self.bad_cycles.get(pair):
                self.conn.execute("UPDATE data_quality_events SET cleared_at=now() WHERE pair=%s AND cleared_at IS NULL",
                                  (pair,))
            if pair in self.alerted:
                self.notify(f"✅ Market data for {pair} is healthy again.")
                self.alerted.discard(pair)
            self.bad_cycles[pair] = 0

    # ----- hourly -----
    def update_regimes(self, closes_by_pair: dict[str, list[tuple[float, float]]] | None = None) -> None:
        for name, p in self.pairs.items():
            try:
                rows = closes_by_pair[name] if closes_by_pair else sources.kraken_daily_closes(p["kraken"])
                time.sleep(0 if closes_by_pair else 1.1)             # Kraken public rate limit
            except Exception as e:
                log.warning("regime data %s failed: %s", name, e)
                continue
            labels = classify_series([c for _, c in rows])
            with self.conn.transaction():
                for (ts, close), r in zip(rows, labels):
                    if r.label == "UNKNOWN":
                        continue
                    self.conn.execute(
                        """INSERT INTO regimes(day, pair, version, label, high_vol, close, ema, ema_slope, vol_30d, vol_pctl)
                           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (day, pair, version) DO NOTHING""",
                        (datetime.fromtimestamp(ts, timezone.utc).date(), name, r.version, r.label, r.high_vol,
                         r.close, r.ema, r.ema_slope_pct, r.vol_30d_annual, r.vol_pctl))
            last = labels[-1] if labels else None
            if last:
                self.regime_cache[name] = {"label": last.label, "high_vol": last.high_vol,
                                           "as_of": datetime.fromtimestamp(rows[-1][0], timezone.utc).date().isoformat()}
        self.last_regime_run = time.time()

    # ----- daily -----
    def daily(self) -> None:
        self.refresh_kraken_pairs()
        try:
            self.refresh_coinbase_listings()
        except Exception as e:
            log.warning("coinbase listings failed: %s", e)
        self.conn.execute("DELETE FROM market_snapshots WHERE ts < now() - make_interval(days => %s)",
                          (SNAPSHOT_RETENTION_DAYS,))
        self.last_daily = datetime.now(timezone.utc).date()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    stop = {"flag": False}
    signal.signal(signal.SIGTERM, lambda *_: stop.update(flag=True))
    conn = db.connect()
    db.migrate(conn)
    tg = json.loads(PRIVATE_CONFIG.read_text()).get("telegram", {})

    def notify(text: str) -> None:
        if tg.get("token") and tg.get("chat_id"):
            try:
                import requests
                requests.post(f"https://api.telegram.org/bot{tg['token']}/sendMessage",
                              data={"chat_id": tg["chat_id"], "text": text}, timeout=15)
            except Exception:
                log.warning("telegram alert failed")

    mon = Monitor(conn, json.loads(UNIVERSE_FILE.read_text()), notify)
    while not stop["flag"]:
        started = time.time()
        try:
            if mon.last_daily != datetime.now(timezone.utc).date():
                mon.daily()
            if mon.monthly_refresh_due():
                log.info("coin-list refresh: %s", mon.monthly_refresh())
            if time.time() - mon.last_regime_run > 3600:
                mon.update_regimes()
            if time.time() - mon.last_scout > scout.SCOUT_INTERVAL_H * 3600:
                mon.last_scout = time.time()
                try:
                    creds = json.loads(REDDIT_CREDS.read_text()) if REDDIT_CREDS.is_file() else None
                    r = scout.run_once(DYNAMIC_FILE.parent, set(mon.pairs), notify, creds)
                    log.info("trend scout: %d headlines, alerts %s, failed %s", r["headlines_24h"], r["alerts_sent"], r["sources_failed"])
                except Exception:
                    log.exception("trend scout failed")
            kr, cb = mon.fetch_quotes()
            mon.cycle(kr, cb)
        except Exception:
            log.exception("monitor cycle failed")
        time.sleep(max(5.0, POLL_S - (time.time() - started)))


if __name__ == "__main__":
    main()
