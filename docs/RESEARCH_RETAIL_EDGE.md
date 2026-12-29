# Can a retail, AI-assisted trader make money? Evidence review (2026-12-29)

Owner's question: "how can I make money on this? ... with the power of AI and my sophisticated bot setup, how is it not possible?"

## What the evidence says
- **Most active retail traders lose money after costs.**
  - Taiwan, 1992–2006: aggregate day-trader returns net of fees were negative in all 15 years; under 1% earned reliably positive returns (Barber, Lee, Liu, Odean).
  - Brazil: "virtually impossible" to day trade for a living; widely reported as ~97% losing (Chague et al.).
  - US: the most active Schwab accounts earned 11.4%/yr vs the market's 17.9% (Barber & Odean 2000).
- **Most retail crypto holders lost money** on bitcoin 2015–2022; large holders sold before drops while small holders kept buying (BIS Bulletin 69, 2023).
- **Professionals mostly fail too:** 85–100% of active US equity funds trailed their index over 3–10 years (S&P SPIVA year-end 2025, via the Canadian scorecard).
- **Retail AI bots:** no independent, verified live track record found. Secondary sources report negative median returns, and most bots trailing buy-and-hold. Treat specific figures as unverified.
- **Trend/time-series momentum in crypto:** the most rigorous studies find it real but concentrated in bull markets and exposed to sharp crashes. This is consistent with our bot sitting in cash during the current bear phase.
- **Carry/basis (funding-rate) trades:** compressed to ~3–5%/yr in 2026, roughly T-bill level or below; also needs derivatives, which policy excludes.
- **Fees:** Kraken Pro tier 1 spot is **0.40% maker / 0.80% taker** (July 2026 schedule; tiers can now also be reached by assets held). Retail limit orders can lower costs (SMU research, equities).

## Why AI plus a good setup doesn't create an edge by itself
- Anything an AI can find in public price data, thousands of others with AI, more capital and lower fees can find too. Simple patterns get competed away.
- Speed games (HFT, arbitrage) are won by co-located firms with near-zero fees; see our live spread check, where fees are 4–8× the opportunity.
- What AI and our setup genuinely provide: discipline (no emotional trades), honest testing (148+ logged trials), 24/7 monitoring, cheap research. These **prevent losses**; they don't manufacture returns.

## Where a small trader has real, if modest, advantages
1. **Patience / sitting in cash:** no benchmark or career pressure; can wait for bull legs (what v1.1 does).
2. **Small size:** can trade mid-sized coins without moving the price (capacity is limited).
3. **Cost control:** the biggest controllable lever (below).
4. **Taxes and holding period:** long-term holding is taxed lower than short-term trading gains [verify with accountant].

## Test run today: fee sensitivity of v1.1 (backtest, upper bound)
| Fee per side | Freqtrade 2023-01 → 2026-11 (hourly stops) | Research engine 2020 → 2026-10 |
|---|---|---|
| 0.80% (taker, current assumption) | +90%, PF 1.84 | +101%, PF 1.70 |
| 0.40% (maker/limit orders) | **+117%, PF 2.14** | **+125%, PF 1.86** |

Upper bound: it assumes every limit order fills. Breakouts often run away from limit orders, so some trades would be missed. Needs a pre-registered test of a limit-order execution variant.

## Sources
- Barber, Lee, Liu, Odean, Taiwan day traders: https://faculty.haas.berkeley.edu/odean/papers/day%20traders/Day%20Trading%20Skill%20110523.pdf
- CNBC on the Brazil study: https://www.cnbc.com/2020/11/20/attention-robinhood-power-users-most-day-traders-lose-money.html
- BIS Bulletin 69: https://www.bis.org/publ/bisbull69.htm
- SPIVA Canada year-end 2025: https://www.spglobal.com/spdji/en/spiva/article/spiva-canada-year-end-2025/
- Talos on funding/basis: https://www.talos.com/insights/following-the-funding-the-shift-towards-the-equity-basis-trade
- Crypto momentum crashes (Springer): https://link.springer.com/article/10.1007/s11408-025-00474-9
- Kraken fee tiers blog: https://blog.kraken.com/product/pro/new-kraken-pro-fee-tiers
- SMU on retail limit orders: https://www.smu.edu/cox/coxtoday-magazine/2025-11-03-patience-in-trading-retail-investors
- AI bot evidence (secondary, unverified): https://ventureburn.com/ai-trading-bots-vs-human-traders-in-2026-what-the-data-actually-shows/
