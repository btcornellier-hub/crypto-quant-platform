"""Render research/results/stocks_protocol_v1.json as tables for docs/STOCKS_PROTOCOL_V1_RESULTS.md.
  PYTHONPATH=. .venv/bin/python -m cqp.stocks.report > /tmp/tables.md"""
from __future__ import annotations

import json

from .run import OUT

NAMES = {"svb_v1": "Crypto volume breakout (unchanged)", "vbo_trail_v1": "Volume breakout + trailing stop",
         "leader_bo_v1": "Leader breakout (trend template)", "gap_go_v1": "Gap-and-go (news/earnings gaps)",
         "xs_mom_v1": "Top-20 momentum rotation", "dual_mom_v1": "Dual momentum (stocks/bonds)",
         "idx_rsi2_v1": "Index dip-buying (uptrend)", "idx_rsi2_bear_v1": "Index dip-buying (downtrend)"}


def pct(x, d=1):
    return "—" if x is None else f"{x * 100:+.{d}f}%"


def num(x, d=2):
    return "—" if x is None else f"{x:.{d}f}"


def main():
    o = json.loads(OUT.read_text())
    fams = o["families"]
    print(f"Data: {o['data']['first']} → {o['data']['last']}; {o['data']['tickers_with_data']} of "
          f"{o['data']['membership_tickers']} historical S&P 500 tickers have price data. Holdout {o['holdout_period']}. "
          f"Total logged trials (crypto + stocks): {o['n_trials_total']}.\n")
    cov = o["data"]["coverage_by_year"]
    print("Coverage of member-days with data: " + ", ".join(f"{y} {v:.0%}" for y, v in cov.items() if int(y) % 3 == 0) + "\n")

    print("### Holdout (opened once)\n")
    print("| Strategy | CAGR | CAGR 2× costs | Worst drop | Sharpe* | Trades/rebal. | Avg invested | SPY at same exposure | Verdict | vs SPY |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for f, fo in fams.items():
        h = fo.get("holdout_result")
        if not isinstance(h, dict):
            continue
        b, s = h["base"], h["stress_2x"]
        ev = b["trades"] if b.get("trades") else b.get("rebalances")
        print(f"| {NAMES[f]} | {pct(b['cagr'])} | {pct(s['cagr'])} | {pct(b['max_drawdown'])} | {num(b['sharpe'])} | {ev} | "
              f"{pct(b['avg_exposure'], 0)} | {pct(h['benchmarks']['SPY at strategy exposure']['total_return'])} total | "
              f"**{h['verdict']}** | {h['return_label']} |")
    bm = next(iter(v for v in fams.values() if isinstance(v.get("holdout_result"), dict)))["holdout_result"]["benchmarks"]
    for k, v in bm.items():
        if k != "SPY at strategy exposure":
            print(f"| *{k}* | {pct(v['cagr'])} | | {pct(v['max_drawdown'])} | {num(v['sharpe'])} | | | | | |")
    print("\n*Sharpe = return above T-bills ÷ volatility.\n")

    print("### Gates detail\n")
    for f, fo in fams.items():
        h = fo.get("holdout_result")
        if isinstance(h, dict):
            failed = [k for k, v in {**h["gates"], **h["secondary"]}.items() if not v]
            st = h.get("stats", {})
            print(f"- **{NAMES[f]}**: failed {failed or 'none'}; deflated-Sharpe prob {num(st.get('deflated_sharpe_prob'))}; "
                  f"expectancy CI {[round(x, 2) for x in st['expectancy_r_ci90']] if st.get('expectancy_r_ci90') else '—'}; "
                  f"after-tax (24%) {pct(h['after_tax_total_return_24pct'])} vs SPY after-tax (15% LT) {pct(h['spy_after_tax_15pct_lt'])}; "
                  f"top-5 trades share of profit {num(h['base'].get('top5_share_of_profit'))}")

    print("\n### Development and validation (defaults)\n")
    print("| Strategy | Dev CAGR | Dev worst drop | Val CAGR | Val 2× costs | Val worst drop | Dev PBO | Market filter adopted? |")
    print("|---|---|---|---|---|---|---|---|")
    for f, fo in fams.items():
        mf = fo.get("mkt_filter", {})
        print(f"| {NAMES[f]} | {pct(fo['dev_default']['cagr'])} | {pct(fo['dev_default']['max_drawdown'])} | "
              f"{pct(fo['val_default']['cagr'])} | {pct(fo['val_stress']['cagr'])} | {pct(fo['val_default']['max_drawdown'])} | "
              f"{num(fo['dev_grid_pbo'])} | {'yes' if mf.get('adopted') else ('no' if mf else 'n/a')} |")

    print("\n### Bear markets (SPY fell ≥15%, peak to trough; full-period run with frozen defaults)\n")
    eps = o["bear_episodes"]
    head = "| Strategy | " + " | ".join(f"{e['from'][:7]}→{e['to'][:7]} (SPY {pct(e['spy'], 0)})" for e in eps) + " |"
    print(head)
    print("|---" * (len(eps) + 1) + "|")
    rows = {NAMES[f]: fo["full_period"]["bear_episodes"] for f, fo in fams.items()}
    rows.update({f"*{k}*": v["bear_episodes"] for k, v in o["full_period_benchmarks"].items()})
    for name, er in rows.items():
        m = {e["from"]: e["strategy"] for e in er}
        print(f"| {name} | " + " | ".join(pct(m.get(e["from"]), 0) for e in eps) + " |")

    print("\n### Full period 2000 → latest (informational; includes data used for tuning)\n")
    print("| Strategy | CAGR | Worst drop | Sharpe* | Ann. return when SPY < 200d | Ann. return when SPY > 200d |")
    print("|---|---|---|---|---|---|")
    for f, fo in fams.items():
        m, rg = fo["full_period"]["metrics"], fo["full_period"]["regimes"]
        print(f"| {NAMES[f]} | {pct(m['cagr'])} | {pct(m['max_drawdown'])} | {num(m['sharpe'])} | "
              f"{pct(rg.get('SPY below 200d', {}).get('ann_return'))} | {pct(rg.get('SPY above 200d', {}).get('ann_return'))} |")
    for k, v in o["full_period_benchmarks"].items():
        m = v["metrics"]
        print(f"| *{k}* | {pct(m['cagr'])} | {pct(m['max_drawdown'])} | {num(m['sharpe'])} | | |")

    print("\n### Risk per trade (dev + validation, 2000–2022; illustrative)\n")
    print("| Strategy | " + " | ".join(f"{float(k):.2%}" for k in next(iter(fams.values())).get("risk_sweep_dev_val", {})) + " |")
    for f, fo in fams.items():
        rs = fo.get("risk_sweep_dev_val")
        if rs:
            print(f"| {NAMES[f]} | " + " | ".join(f"{pct(v['cagr'])} CAGR / {pct(v['max_drawdown'], 0)} drop" for v in rs.values()) + " |")
    print(f"\nCore/satellite combination: {json.dumps(o['core_sat_v1'], default=str)}")


if __name__ == "__main__":
    main()
