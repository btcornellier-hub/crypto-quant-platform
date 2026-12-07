"""Download daily stock/ETF history from Yahoo Finance into user_data/data/stocks (STOCKS_PROTOCOL_v1 §1).
  PYTHONPATH=. .venv/bin/python tools/fetch_stocks.py           # all point-in-time S&P 500 tickers + ETFs + ^IRX
  PYTHONPATH=. .venv/bin/python tools/fetch_stocks.py SPY QQQ   # selected tickers
Writes research/results/stocks_fetch_log.json (which tickers had no data: survivorship evidence)."""
import sys
import time

import requests

from cqp.stocks import data as D


def main(argv):
    tickers = argv or (D.ETFS + [D.TBILL] + D.membership_tickers())
    s = requests.Session()
    s.headers["User-Agent"] = "Mozilla/5.0 (research backtest)"
    ok, missing, failed = [], [], {}
    for k, t in enumerate(tickers):
        try:
            df = D.fetch_one(t, s)
        except Exception as e:  # network/parse errors are recorded, never silently dropped
            failed[t] = repr(e)[:200]
            continue
        if df is None:
            missing.append(t)
        else:
            D.save_cached(t, df)
            ok.append(t)
        if k % 50 == 0:
            print(f"{k}/{len(tickers)} ok={len(ok)} missing={len(missing)} failed={len(failed)}", flush=True)
        time.sleep(0.15)
    D.write_json(D.ROOT / "research" / "results" / "stocks_fetch_log.json",
                 {"ts": time.strftime("%Y-%m-%d %H:%M:%S"), "ok": len(ok), "missing": missing, "failed": failed})
    print(f"done ok={len(ok)} missing={len(missing)} failed={len(failed)}")


if __name__ == "__main__":
    main(sys.argv[1:])
