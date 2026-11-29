"""Monthly automatic coin-list refresh (decision D24). The fixed base list (config/universe.json) always stays;
up to MAX_TOTAL - len(base) extra coins are added by the same mechanical rule as PROTOCOL_v3, plus a minimum
listing age, so brand-new launches are never picked up. Output: risk_state/universe.dynamic.json, which the
market monitor, the strategies' risk grouping and Freqtrade (RemotePairList, append mode) all read."""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path

from . import sources

MIN_VOLUME_USD = 1_000_000
MAX_SPREAD = 0.005
MIN_DAYS_LISTED = 60
MAX_TOTAL = 30
EXCLUDE = {"USDT", "USDC", "USDG", "DAI", "PYUSD", "EURC", "TUSD", "USDE", "USDS", "FDUSD", "RLUSD", "USD1",
           "EUR", "GBP", "AUD", "CAD", "CHF", "JPY", "PAXG", "XAUT", "SOFID"}
MEME = {"DOGE", "PEPE", "SHIB", "BONK", "PENGU", "TRUMP", "WIF", "FLOKI", "FARTCOIN", "POPCAT", "MOG", "BRETT",
        "PNUT", "SPX", "TURBO", "MEW", "BOME", "MEME", "NEIRO", "GIGA", "PUMP"}
ALIAS = {"XBT": "BTC", "XDG": "DOGE"}


def select(asset_pairs: dict, tickers: dict, coinbase_ids: set[str], base_pairs: set[str],
           days_listed) -> list[dict]:
    """Pure selection given exchange data. `days_listed(altname) -> int` counts Kraken daily candles."""
    cands = []
    for key, v in asset_pairs.items():
        ws = v.get("wsname") or ""
        if not ws.endswith("/USD") or v.get("status") != "online" or key not in tickers:
            continue
        base = ALIAS.get(ws.split("/")[0], ws.split("/")[0])
        pair = f"{base}/USD"
        if base in EXCLUDE or pair in base_pairs or f"{base}-USD" not in coinbase_ids:
            continue
        t = tickers[key]
        bid, ask = float(t["b"][0]), float(t["a"][0])
        vol = float(t["v"][1]) * float(t["p"][1])
        spread = (ask - bid) / ((ask + bid) / 2) if bid > 0 and ask > 0 else 1.0
        if vol < MIN_VOLUME_USD or spread > MAX_SPREAD:
            continue
        cands.append({"pair": pair, "kraken": v["altname"], "coinbase": f"{base}-USD",
                      "group": "meme" if base in MEME else "alt", "volume_24h_usd": round(vol), "spread": spread})
    cands.sort(key=lambda c: -c["volume_24h_usd"])
    out = []
    for c in cands:
        if len(out) >= max(0, MAX_TOTAL - len(base_pairs)):
            break
        if days_listed(c["kraken"]) >= MIN_DAYS_LISTED:
            out.append(c)
    return out


def refresh(base_universe: dict, out_file: Path, notify=lambda text: None) -> dict:
    base_pairs = {p["pair"] for p in base_universe["pairs"]}
    asset_pairs = sources.kraken_get("AssetPairs")["result"]
    tickers = sources.kraken_get("Ticker")["result"]
    cb = {p["id"] for p in sources.coinbase_products() if p.get("status") == "online"}

    def days_listed(alt: str) -> int:
        time.sleep(1.1)                                   # Kraken public rate limit
        try:
            return len(sources.kraken_daily_closes(alt))
        except Exception:
            return 0

    chosen = select(asset_pairs, tickers, cb, base_pairs, days_listed)
    previous = set()
    if out_file.exists():
        try:
            previous = set(json.loads(out_file.read_text()).get("pairs", []))
        except Exception:
            pass
    now = {c["pair"] for c in chosen}
    doc = {"pairs": [c["pair"] for c in chosen], "refresh_period": 3600, "meta": chosen,
           "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "rule": f"Kraken+Coinbase USD, >= ${MIN_VOLUME_USD:,} 24h volume, spread <= {MAX_SPREAD:.1%}, "
                   f">= {MIN_DAYS_LISTED} days listed, max {MAX_TOTAL} coins incl. base"}
    tmp = out_file.with_suffix(".tmp")
    tmp.write_text(json.dumps(doc, indent=1))
    tmp.chmod(0o644)
    tmp.replace(out_file)
    added, dropped = sorted(now - previous), sorted(previous - now)
    if added or dropped:
        notify("🔄 Monthly coin-list refresh (PAPER bots): "
               + (f"added {', '.join(added)}" if added else "no additions")
               + (f"; removed {', '.join(dropped)}" if dropped else "")
               + f". Fixed base list unchanged ({len(base_pairs)} coins). Open positions in removed coins are still managed to exit.")
    return {"added": added, "dropped": dropped, "pairs": sorted(now)}


def load_dynamic(path: Path) -> list[dict]:
    try:
        return json.loads(path.read_text()).get("meta", [])
    except Exception:
        return []
