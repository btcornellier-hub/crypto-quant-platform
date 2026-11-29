"""Mechanical universe selection (protocol v3). Run once; output is committed with its date so the
choice can't be revised after seeing results.
Rule: Kraken USD spot pairs, online, 24h volume >= $1M, not a stablecoin / fiat / commodity token,
with a Coinbase USD listing (cross-check) and Binance USDT spot history (backtest data). Top 30 by volume."""
import json
import sys
import urllib.request
from datetime import datetime, timezone

EXCLUDE = {"USDT", "USDC", "USDG", "DAI", "PYUSD", "EURC", "TUSD", "USDE", "USDS", "FDUSD", "RLUSD", "USD1",
           "EUR", "GBP", "AUD", "CAD", "CHF", "JPY", "PAXG", "XAUT", "SOFID"}
MEME = {"DOGE", "PEPE", "SHIB", "BONK", "PENGU", "TRUMP", "WIF", "FLOKI", "FARTCOIN", "POPCAT", "MOG", "BRETT",
        "PNUT", "SPX", "TURBO", "MEW", "BOME", "MEME", "NEIRO", "GIGA", "PUMP"}
CORE10 = {"BTC", "ETH", "SOL", "XRP", "DOGE", "PEPE", "SHIB", "BONK", "PENGU", "TRUMP"}
ALIAS = {"XBT": "BTC", "XDG": "DOGE"}


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "cqp-universe/1"})
    return json.loads(urllib.request.urlopen(req, timeout=60).read())


def binance_has(sym):
    try:
        req = urllib.request.Request(f"https://data.binance.vision/data/spot/monthly/klines/{sym}USDT/1d/{sym}USDT-1d-2026-09.zip",
                                     method="HEAD")
        return urllib.request.urlopen(req, timeout=30).status == 200
    except Exception:
        return False


def main():
    pairs = get("https://api.kraken.com/0/public/AssetPairs")["result"]
    tick = get("https://api.kraken.com/0/public/Ticker")["result"]
    cb = {p["id"] for p in get("https://api.exchange.coinbase.com/products") if p.get("status") == "online"}
    rows = []
    for key, v in pairs.items():
        ws = v.get("wsname") or ""
        if not ws.endswith("/USD") or v.get("status") != "online" or key not in tick:
            continue
        base = ALIAS.get(ws.split("/")[0], ws.split("/")[0])
        if base in EXCLUDE:
            continue
        t = tick[key]
        vol = float(t["v"][1]) * float(t["p"][1])
        if vol < 1_000_000:
            continue
        rows.append({"base": base, "kraken": v["altname"], "kraken_vol_24h_usd": round(vol), "coinbase": f"{base}-USD"})
    rows.sort(key=lambda r: -r["kraken_vol_24h_usd"])
    chosen = []
    for r in rows:
        r["coinbase_listed"] = r["coinbase"] in cb
        r["binance_history"] = binance_has(r["base"])
        if r["coinbase_listed"] and r["binance_history"]:
            r["group"] = "meme" if r["base"] in MEME else ("core" if r["base"] in ("BTC", "ETH", "SOL", "XRP") else "alt")
            r["new_vs_original_10"] = r["base"] not in CORE10
            chosen.append(r)
        if len(chosen) >= 30:
            break
    out = {"selected_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "rule": __doc__.strip(),
           "candidates_considered": rows, "selected": chosen}
    json.dump(out, open(sys.argv[1], "w"), indent=1)
    print(f"{len(rows)} liquid candidates; selected {len(chosen)}:")
    for r in chosen:
        print(f"  {r['base']:8s} {r['group']:5s} ${r['kraken_vol_24h_usd']/1e6:7.2f}M {'NEW' if r['new_vs_original_10'] else ''}")
    print("excluded (no Coinbase or Binance history):", [r["base"] for r in rows if not (r.get("coinbase_listed") and r.get("binance_history"))][:40])


if __name__ == "__main__":
    main()
