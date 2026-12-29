"""Trend scout (owner request 2026-12-29). Research leads only: it never trades, changes lists or approves anything.

Every SCOUT_MINUTES minutes (default 10, env CQP_SCOUT_MINUTES, minimum 5):
  1. Mentions: counts coin mentions in headlines from crypto news RSS feeds (CoinDesk, Cointelegraph, Decrypt) and, if
     Reddit credentials exist on the server, in new posts of a few crypto subreddits.
  2. Attention: CoinGecko trending list.
  3. Market check ("legitimacy and volume"): Kraken USD pair online AND Coinbase listed, 24h volume >= $1M, spread
     <= 0.5%, listed >= 60 days on Kraken, not a stablecoin, and Kraken volume today vs 7-day average.
  4. Alerts via Telegram when a verified coin shows a mention surge or trending rank plus rising volume
     (at most one alert per coin per 7 days).

All fetched text is UNTRUSTED DATA. It is only tokenised and counted. It is never executed, never followed and never
passed to an LLM as instructions. Headlines in alerts are stripped of links and truncated.
State: risk_state/scout_history.json (daily mention counts), risk_state/scout.json (last run, candidates)."""
from __future__ import annotations

import json
import logging
import os
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
from defusedxml import ElementTree as SafeET

from . import sources
from .universe_refresh import ALIAS, EXCLUDE, MAX_SPREAD, MIN_DAYS_LISTED, MIN_VOLUME_USD

log = logging.getLogger("scout")
UA = {"User-Agent": "cqp-scout/1.0 (research; contact via repository owner)"}
RSS = {"coindesk": "https://www.coindesk.com/arc/outboundfeeds/rss/",
       "cointelegraph": "https://cointelegraph.com/rss",
       "decrypt": "https://decrypt.co/feed"}
SUBREDDITS = ["CryptoCurrency", "CryptoMarkets", "altcoin"]
TRENDING_URL = "https://api.coingecko.com/api/v3/search/trending"
MARKETS_URL = "https://api.coingecko.com/api/v3/coins/markets?vs_currency=usd&order=market_cap_desc&per_page=250&page=1"
SCOUT_MINUTES = max(5, int(os.environ.get("CQP_SCOUT_MINUTES", "10")))   # one pass takes ~15s; >= 5 min keeps free feeds happy
SURGE_RATIO, SURGE_MIN = 3.0, 3            # mentions in 24h >= 3x the prior daily average and >= 3
TRENDING_TOP = 7
VOLUME_RATIO = 1.5                         # Kraken 24h volume >= 1.5x the 7-day average
ALERT_COOLDOWN_DAYS = 7
MAX_RANK = 500
STOPWORDS = {"THE", "AND", "FOR", "ARE", "NOT", "BUT", "ALL", "NEW", "CEO", "SEC", "ETF", "USA", "NOW", "TOP", "WHY",
             "HOW", "ONE", "GAS", "ANY", "CAN", "OUT", "BIG", "WIN", "AI", "US", "UK", "EU", "IPO", "GDP", "CPI", "FED",
             "API", "NFT", "DAO", "DEX", "CEX", "ATH", "USD", "OPEN", "NEAR", "LINK", "SUN", "GOLD", "MOVE", "ME",
             "JUST", "HOT", "KEY", "SAFE", "REAL", "FUN", "TRUE", "ALT", "MEME", "PUMP", "PEOPLE", "EDGE", "WAVES",
             "BAND", "ZRX", "POWR", "GRASS", "ACT", "BOND", "LIT", "MASK", "SOFI", "SAND", "BLUR"}


# ---------------- fetching (each source fails independently) ----------------
def fetch_rss(url: str, timeout: float = 20) -> list[dict]:
    r = requests.get(url, headers=UA, timeout=timeout)
    r.raise_for_status()
    root = SafeET.fromstring(r.content)
    out = []
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        pub = item.findtext("pubDate") or ""
        try:
            ts = datetime.strptime(pub[:25].strip(), "%a, %d %b %Y %H:%M:%S").replace(tzinfo=timezone.utc)
        except ValueError:
            ts = datetime.now(timezone.utc)
        if title:
            out.append({"title": title[:300], "ts": ts})
    return out


def fetch_reddit(creds: dict | None, timeout: float = 20) -> list[dict]:
    """New posts from SUBREDDITS. Uses OAuth (client credentials) when creds are configured; otherwise skipped."""
    if not creds or not creds.get("client_id") or not creds.get("client_secret"):
        return []
    tok = requests.post("https://www.reddit.com/api/v1/access_token", auth=(creds["client_id"], creds["client_secret"]),
                        data={"grant_type": "client_credentials"}, headers=UA, timeout=timeout).json()["access_token"]
    out = []
    for sub in SUBREDDITS:
        r = requests.get(f"https://oauth.reddit.com/r/{sub}/new?limit=100", headers={**UA, "Authorization": f"bearer {tok}"},
                         timeout=timeout)
        r.raise_for_status()
        for c in r.json().get("data", {}).get("children", []):
            d = c.get("data", {})
            out.append({"title": str(d.get("title", ""))[:300], "ts": datetime.fromtimestamp(float(d.get("created_utc", 0)), timezone.utc)})
        time.sleep(1.0)
    return out


def fetch_trending(timeout: float = 20) -> dict[str, int]:
    r = requests.get(TRENDING_URL, headers=UA, timeout=timeout)
    r.raise_for_status()
    out = {}
    for i, c in enumerate(r.json().get("coins", [])):
        sym = str(c.get("item", {}).get("symbol", "")).upper()
        if sym and sym not in out:
            out[sym] = i + 1
    return out


def fetch_names(timeout: float = 30) -> dict[str, dict]:
    """symbol -> {name, rank} for the top 250 coins by market cap."""
    r = requests.get(MARKETS_URL, headers=UA, timeout=timeout)
    r.raise_for_status()
    out = {}
    for c in r.json():
        sym = str(c.get("symbol", "")).upper()
        if sym and sym not in out:
            out[sym] = {"name": str(c.get("name", "")), "rank": c.get("market_cap_rank")}
    return out


# ---------------- pure logic (unit-tested) ----------------
def count_mentions(titles: list[str], symbols: set[str], names: dict[str, str]) -> dict[str, int]:
    """Count headlines mentioning each symbol: '$SYM' anywhere, bare 'SYM' as an uppercase word (len >= 3, not a
    stopword), or the coin's full name as a whole word (case-insensitive, names >= 4 chars). One count per headline."""
    name_re = {s: re.compile(r"\b" + re.escape(n) + r"\b", re.I) for s, n in names.items()
              if s in symbols and len(n) >= 4 and s not in STOPWORDS and n.upper() not in STOPWORDS}
    counts: dict[str, int] = {}
    for t in titles:
        words = set(re.findall(r"\b[A-Z0-9]{2,10}\b", t))
        tagged = {w.upper() for w in re.findall(r"\$([A-Za-z0-9]{2,10})\b", t)}
        hit = set()
        for s in symbols:
            if s in tagged or (s in words and len(s) >= 3 and s not in STOPWORDS) or (s in name_re and name_re[s].search(t)):
                hit.add(s)
        for s in hit:
            counts[s] = counts.get(s, 0) + 1
    return counts


def baseline(history: dict, sym: str, today: str, days: int = 7) -> float | None:
    """Average daily mentions over the prior `days` days that have data (None if fewer than 3 such days)."""
    d0 = datetime.fromisoformat(today).date()
    vals = [history[k].get(sym, 0) for k in history
            if 1 <= (d0 - datetime.fromisoformat(k).date()).days <= days]
    return sum(vals) / len(vals) if len(vals) >= 3 else None


def evaluate(sym: str, mentions_24h: int, base: float | None, trend_rank: int | None, market: dict | None) -> dict:
    surge = base is not None and mentions_24h >= SURGE_MIN and mentions_24h >= SURGE_RATIO * max(base, 0.5)
    trending = trend_rank is not None and trend_rank <= TRENDING_TOP
    m = market or {}
    checks = {
        "kraken_usd_and_coinbase": bool(m.get("on_kraken") and m.get("on_coinbase")),
        "volume_ge_1m": m.get("volume_24h_usd", 0) >= MIN_VOLUME_USD,
        "spread_le_0.5pct": m.get("spread", 1.0) <= MAX_SPREAD,
        "listed_ge_60d": m.get("days_listed", 0) >= MIN_DAYS_LISTED,
        "not_stablecoin": sym not in EXCLUDE,
        "rank_le_500": m.get("rank") is None or m.get("rank") <= MAX_RANK,
    }
    rising = m.get("volume_ratio", 0) >= VOLUME_RATIO
    return {"symbol": sym, "mentions_24h": mentions_24h, "baseline": base, "trending_rank": trend_rank,
            "surge": bool(surge), "trending": trending, "volume_rising": rising, "checks": checks,
            "verified": all(checks.values()), "alert": bool((surge or trending) and rising and all(checks.values())),
            **{k: m.get(k) for k in ("volume_24h_usd", "volume_ratio", "spread", "days_listed", "rank")}}


def clean_headline(t: str) -> str:
    t = re.sub(r"https?://\S+", "", t)
    t = re.sub(r"[\x00-\x1f]", " ", t)
    return (t[:110] + "…") if len(t) > 110 else t


def format_alert(e: dict, in_universe: bool, heads: list[str]) -> str:
    why = []
    if e["surge"]:
        why.append(f"headline mentions {e['mentions_24h']} in 24h vs {e['baseline']:.1f}/day before")
    if e["trending"]:
        why.append(f"CoinGecko trending #{e['trending_rank']}")
    lines = [f"🔎 TREND SCOUT: research lead, not a trade: {e['symbol']}",
             "Why: " + "; ".join(why),
             f"Market check ✔: Kraken 24h volume ${e['volume_24h_usd']:,.0f} ({e['volume_ratio']:.1f}× 7-day avg), "
             f"spread {e['spread']:.2%}, listed {e['days_listed']} days, on Coinbase"
             + (f", market-cap rank {e['rank']}" if e.get("rank") else ""),
             ("Already in the bots' coin list (they trade it when their rules fire)." if in_universe else
              "NOT in the bots' coin list.")]
    if heads:
        lines.append("Headlines (unverified): " + " | ".join(clean_headline(h) for h in heads[:2]))
    lines.append(f"To test it: tell the assistant \"investigate {e['symbol']}\". Nothing changes without your approval.")
    return "\n".join(lines)


# ---------------- orchestration ----------------
def market_snapshot(syms: set[str]) -> dict[str, dict]:
    ap = sources.kraken_get("AssetPairs")["result"]
    tk = sources.kraken_get("Ticker")["result"]
    cb = {p["id"] for p in sources.coinbase_products() if p.get("status") == "online"}
    out = {}
    for key, v in ap.items():
        ws = v.get("wsname") or ""
        if not ws.endswith("/USD") or v.get("status") != "online" or key not in tk:
            continue
        base = ALIAS.get(ws.split("/")[0], ws.split("/")[0])
        if base not in syms:
            continue
        t = tk[key]
        bid, ask = float(t["b"][0]), float(t["a"][0])
        out[base] = {"on_kraken": True, "on_coinbase": f"{base}-USD" in cb, "kraken_alt": v["altname"],
                     "volume_24h_usd": float(t["v"][1]) * float(t["p"][1]),
                     "spread": (ask - bid) / ((ask + bid) / 2) if bid > 0 and ask > 0 else 1.0}
    return out


def kraken_volume_history(alt: str) -> tuple[int, float]:
    """(days listed, today's 24h volume / average of the prior 7 daily volumes) from Kraken daily OHLC."""
    r = requests.get(f"https://api.kraken.com/0/public/OHLC?pair={alt}&interval=1440", headers=UA, timeout=20).json()
    rows = next(iter(v for k, v in r.get("result", {}).items() if k != "last"), [])
    vols = [float(x[6]) * float(x[5]) for x in rows]           # base volume x vwap
    if len(vols) < 9:
        return len(rows), 0.0
    prior = vols[-9:-2]
    return len(rows), (vols[-2] / (sum(prior) / len(prior))) if sum(prior) > 0 else 0.0


def run_once(state_dir: Path, universe_pairs: set[str], notify=lambda text: None, reddit_creds: dict | None = None,
             now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    today = now.date().isoformat()
    hist_f, out_f = state_dir / "scout_history.json", state_dir / "scout.json"
    history = json.loads(hist_f.read_text()) if hist_f.exists() else {}
    alerted = (json.loads(out_f.read_text()).get("alerted", {}) if out_f.exists() else {})
    errors, items = [], []
    for name, url in RSS.items():
        try:
            items += [(name, x) for x in fetch_rss(url)]
        except Exception as e:
            errors.append(f"{name}: {type(e).__name__}")
    try:
        items += [("reddit", x) for x in fetch_reddit(reddit_creds)]
    except Exception as e:
        errors.append(f"reddit: {type(e).__name__}")
    trending, names = {}, {}
    try:
        trending = fetch_trending()
    except Exception as e:
        errors.append(f"coingecko_trending: {type(e).__name__}")
    try:
        names = fetch_names()
    except Exception as e:
        errors.append(f"coingecko_markets: {type(e).__name__}")
    # Symbols worth considering: anything Kraken lists against USD (so the market check is possible at all)
    ap = sources.kraken_get("AssetPairs")["result"]
    syms = {ALIAS.get(v["wsname"].split("/")[0], v["wsname"].split("/")[0]) for v in ap.values()
            if (v.get("wsname") or "").endswith("/USD") and v.get("status") == "online"} - EXCLUDE
    recent = [x for _, x in items if x["ts"] >= now - timedelta(hours=24)]
    counts = count_mentions([x["title"] for x in recent], syms, {s: d["name"] for s, d in names.items()})
    history[today] = counts                     # today's bucket = latest rolling-24h view
    history = {k: v for k, v in history.items() if (now.date() - datetime.fromisoformat(k).date()).days <= 30}
    interesting = {s for s, c in counts.items() if c >= SURGE_MIN} | {s for s, r in trending.items() if r <= TRENDING_TOP and s in syms}
    market = market_snapshot(interesting) if interesting else {}
    evals = []
    for s in sorted(interesting):
        m = market.get(s)
        if m:
            time.sleep(1.1)
            try:
                m["days_listed"], m["volume_ratio"] = kraken_volume_history(m["kraken_alt"])
            except Exception:
                m["days_listed"], m["volume_ratio"] = 0, 0.0
            m["rank"] = (names.get(s) or {}).get("rank")
        evals.append(evaluate(s, counts.get(s, 0), baseline(history, s, today), trending.get(s), m))
    sent = []
    for e in evals:
        last = alerted.get(e["symbol"])
        if e["alert"] and (not last or (now - datetime.fromisoformat(last)).days >= ALERT_COOLDOWN_DAYS):
            heads = [x["title"] for x in recent if e["symbol"] in count_mentions([x["title"]], {e["symbol"]},
                                                                                  {e["symbol"]: (names.get(e["symbol"]) or {}).get("name", "")})]
            notify(format_alert(e, f"{e['symbol']}/USD" in universe_pairs, heads))
            alerted[e["symbol"]] = now.isoformat(timespec="seconds")
            sent.append(e["symbol"])
    doc = {"ran_at": now.isoformat(timespec="seconds"), "headlines_24h": len(recent), "sources_failed": errors,
           "evaluated": evals, "alerts_sent": sent, "alerted": alerted}
    for f, d in ((hist_f, history), (out_f, doc)):
        tmp = f.with_suffix(".tmp")
        tmp.write_text(json.dumps(d, indent=1, default=str))
        tmp.replace(f)
    return doc


if __name__ == "__main__":
    import argparse
    ap_ = argparse.ArgumentParser()
    ap_.add_argument("--state-dir", default="risk_state")
    a = ap_.parse_args()
    Path(a.state_dir).mkdir(parents=True, exist_ok=True)
    uni = {p["pair"] for p in json.loads(Path("config/universe.json").read_text())["pairs"]}
    d = run_once(Path(a.state_dir), uni, notify=lambda t: print("---- WOULD ALERT ----\n" + t))
    print(json.dumps({k: d[k] for k in ("ran_at", "headlines_24h", "sources_failed", "alerts_sent")}, indent=1))
    for e in d["evaluated"]:
        print(f"{e['symbol']:8s} mentions {e['mentions_24h']:3d} base {e['baseline']} trend {e['trending_rank']} "
              f"verified {e['verified']} vol_ratio {e.get('volume_ratio')} alert {e['alert']}")
