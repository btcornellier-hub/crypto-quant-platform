# Decision Log

Every material decision is recorded here: date, decision, rationale, and who approved it. Changes to risk limits, capital, live trading or strategy versions **require the owner's explicit approval**.

## Open decisions (awaiting owner)

| ID | Question | Recommendation | Owner answer |
|---|---|---|---|
| D1 | ~~Custom platform vs framework~~ | — | **Superseded by D7** |
| D2 | Should the primary objective be "beat BTC/ETH buy-and-hold and cash on a risk-adjusted, after-cost, after-tax basis; else recommend passive"? | Yes (§1) | _pending_ |
| D3 | ~~BTC/ETH-only universe~~ | — | **Superseded by D8** |
| D4 | ~~Coinbase as primary exchange~~ | — | **Superseded by D7 (Kraken)** |
| D5 | ~~Three-way data split~~ | — | **Superseded:** fast path uses dev 2021–2023 / out-of-sample 2024–Oct 2026 (see TRIAL_LOG) |
| D10 | Should we go live with $250–500 after 30 clean paper days? | Decide after the paper results | _pending_ |

### Platform v2 decisions (see docs/PLATFORM_V2_PLAN.md §11)
| ID | Question | Recommendation | Owner answer |
|---|---|---|---|
| D11 | Should the §4.1 risk parameters be approved (cost-inclusive sizing, breach procedures)? | Approve | **Approved 2026-11-28** |
| D12 | Should we accept that gap losses can exceed limits at 30% exposure? | Accept for paper; revisit before live | **Approved 2026-11-28** |
| D13 | Should v2 keep running as a reference challenger (ineligible for live)? | Yes | **Approved 2026-11-28** |
| D14 | Should the droplet be resized to 4 GB (+≈$12/mo)? | Yes | **Approved 2026-11-28** |
| D15 | Should AI agents be self-hosted (Messages API) or run on Managed Agents? | Self-hosted | **Approved 2026-11-28** |
| D16 | What should the AI model policy and monthly AI budget cap be? | Opus 5.5 research; Haiku 5.5 chat optional; $25/mo cap | **Approved 2026-11-28** |
| D17 | Should established meme coins be eligible for challengers, with emerging tokens quarantined? | Yes | **Approved 2026-11-28** |
| D18 | Should Phase 1 start? | After D11–D17 | **Approved 2026-11-28** |

### Phase 3 outcome decisions (see docs/PHASE3_VALIDATION.md)
| ID | Question | Recommendation | Owner answer |
|---|---|---|---|
| D19 | How should we proceed after all six families were rejected? (A) Pause: shrink to minimal cost, put capital in a passive allocation. (B) One cheap, final, pre-registered revision tested on the untouched holdout, then stop if it fails. (C) Continue Phases 4–5 as planned (+$12 server, +$25 AI) | **B**, with an explicit stop rule; C is not justified on current evidence | **Option B chosen 2026-11-28** (owner: "a fun side venture to capture trends") |
| D20 | If B: should risk per trade be raised from 0.3% to test whether more capital deployment helps (e.g. 0.75%, still under the 10%/30% caps)? Owner risk decision; requires authenticator re-approval of limits | Owner's call. 0.3% makes even good signals immaterial at $1,000 | **0.75% for research (owner asked for "slightly less risk aversion")**; live use needs authenticator re-approval |
| D21 | Should strategies be benchmarked against Bitcoin at the strategy's **actual** average exposure (instead of a fixed 30%), applied only to new pre-registered versions? | Yes, for v2 of the protocol, declared before testing | **Adopted in PROTOCOL_v2 (owner did not object; can be revisited)** |

### Stocks pivot (2026-12-07; see strategies/STOCKS_PROTOCOL_v1.md)
| ID | Question | Recommendation | Owner answer |
|---|---|---|---|
| D25 | Should the crypto paper bots keep running while stock research runs, or be stopped? | Keep them running (cost ≈ $0 extra, evidence keeps accruing) until stock results exist | _pending_ |
| D26 | Approve the proposed stock limits (1.5% risk/trade, 20% position, 100% exposure, 4%/8% daily/weekly, 25% drawdown halt) for paper use? | Decide after the holdout results; values may be lowered if drawdowns are large | _pending_ |
| D27 | Which broker for stock paper/live trading (needs an API with a paper account, fractional shares, no commissions)? | Decide after results; evaluate options then | _pending_ |
| D28 | Owner's federal tax bracket for after-tax comparisons (24% short-term assumed) | Owner to confirm | _pending_ |
| D29 | After Stocks Protocol v1 (no active strategy beat SPY; breakouts mainly cut bear-market losses): (A) passive core (SPY/QQQ, optionally a trend rule) + no active trading; (B) passive core + small paper-only breakout satellite with the market filter, judged on new data; (C) a v2 breakout protocol (new rules, forward/paper data only, since the holdout is used) | A or B; C only with point-in-time small/mid-cap data, where big runners mostly occur | _pending_ |

## Decided

| Date | ID | Decision | Rationale | Approved by |
|---|---|---|---|---|
| 2026-11-25 | P1 | No leverage, derivatives or short selling before live deployment | Owner requirement | Owner (project brief) |
| 2026-11-25 | P2 | Real-money trading disabled by default; two-key enablement | Owner requirement / capital preservation | Owner (project brief) |
| 2026-11-25 | P3 | No LLM authority over orders, risk limits or production strategies | Owner requirement | Owner (project brief) |
| 2026-11-25 | P4 | Exchange API keys: view + trade only; withdrawals and transfers disabled; never shared in chat | Security | Owner (project brief) |
| 2026-11-25 | D7 | **Fast path:** use Freqtrade 2026.10 (established open-source bot) on **Kraken**. Coinbase is not supported by Freqtrade (verified in its source code). | Owner wants a viable system now without reinventing the wheel | Owner |
| 2026-11-25 | D8 | Two sleeves: core (BTC/ETH/SOL/XRP, ~75%) plus a **meme sleeve capped at 25%** (DOGE, PEPE, SHIB, BONK, PENGU, TRUMP; exchange-listed only; max 3 positions) | Owner request; cap limits damage from meme crashes | Owner |
| 2026-11-25 | D2 | Primary yardstick: beat BTC/ETH buy-and-hold and cash after costs; recommend passive investing if not | Owner proceeded on this basis | Owner (implicit) |
| 2026-11-25 | — | Owner resides in **Florida**; Kraken excludes only ME and NY | Exchange eligibility | Owner |
| 2026-11-25 | — | Paper-trading period shortened to ≥30 days (from 90) for the fast path; live pilot capped at $250–500 | Owner timeline; the small pilot is the real test | Owner |
| 2026-11-25 | D9 | Start ≥30-day paper trading of TrendTwoSleeve v2 ($5,000 simulated) on a DigitalOcean server | Owner said "yes, let's start" | Owner |
| 2026-11-28 | — | Paper trading of TrendTwoSleeve v2 started on the server; parameters frozen for the evaluation period | Execution of D9 | Owner |
| 2026-11-28 | — | Owner issued the Platform v2 brief: $1,000 initial capital, independent risk engine, research agents, champion/challenger, 7-phase plan; no material changes before approval | New direction | Owner |
| 2026-11-28 | D11–D18 | Owner approved all Platform v2 recommendations (risk limits incl. cost-inclusive sizing and breach procedures; 30% exposure accepted for paper; v2 kept as paper reference; 4 GB droplet; self-hosted AI agents; Opus 5.5 research / Haiku 5.5 chat optional / $25 AI cap; meme coins eligible for challengers, emerging tokens quarantined; Phase 1 start) | See PLATFORM_V2_PLAN §11 | Owner |
| 2026-11-28 | — | Droplet weekly backups enabled; Telegram 2-step verification enabled | Security | Owner |
| 2026-11-28 | D11 | Risk limits v1 approved on the server with the owner's authenticator code (recorded in the approvals table) | Phase 1 install | Owner |
| 2026-11-28 | — | Phase 3 executed under the pre-registered protocol: 92 logged runs, all six families REJECTED (gate 2), holdout not opened | Evidence | Protocol |
| 2026-11-28 | — | Protocol v2 executed: volume_breakout_v1 classified PAPER CHALLENGER CANDIDATE; others rejected; holdout now used for these four families | Evidence | Protocol v2 |
| 2026-11-28 | D20 | Risk limits v2 (0.75% risk per trade) approved on the server with the owner's authenticator code (hash 9b14f73e1298) | Phase 3 install | Owner |
| 2026-11-28 | — | Paper challenger volume_breakout_v1 started (paper, $1,000, enforced); v2 reference continues (monitor-only) | Protocol v2 | Owner |
| 2026-11-28 | — | Phase 5 built: deterministic reports + Telegram management bot; AI assistant uses Claude Opus 5.5 (D16 default) with low effort for chat, server-side refusal fallback, $25/month and $0.50/question caps | D16 | Owner (D16) |
| 2026-11-28 | D22 | Owner chose to raise risk per trade to 1.0% (option A) and to expand coins/strategies (option C); implement next session; options B (bigger caps) and D (more capital) deferred | More meaningful position sizes; faster evidence | Owner |
| 2026-11-29 | — | Protocol v3 executed: volume_breakout_v1 passed the cross-asset gate (13 unseen coins) narrowly; challenger upgraded to v1.1 (23 coins); limits v3 (1%) committed, pending owner TOTP approval | D22 + Protocol v3 | Protocol |
| 2026-11-29 | D22 | Risk limits v3 (1% risk per trade) approved on the server with the owner's authenticator code; challenger v1.1 (23 coins) running | Protocol v3 install | Owner |
| 2026-11-29 | — | Protocol v4 (gain-protection exit, v1.2) REJECTED by its pre-registered sanity check; not deployed; server upgrade not needed | Engine +6% vs +101%; Freqtrade −22% vs +68% | Protocol |
| 2026-11-29 | D23 | Owner chose a faster path: open a Kraken account now; build Phase 6 live plumbing; candidate live micro-pilot (~$250 at 1% risk) after ~4 weeks of clean operation, replacing the 60-day/30-trade precondition for the *pilot only* (scaling still evidence-based). Go-live still needs the owner's explicit approval + authenticator code | Owner wants real-world progress sooner; worst realistic pilot loss ≈ $25–50 | Owner (to confirm at go-live) |
| 2026-11-29 | D24 | Monthly automatic coin-list refresh (Option 1): rule-based additions/removals, minimum 60 days listed; no day-one launches | Catch coins that become established | Owner |
| 2026-11-29 | — | Live pilot capital starts at $100 (owner deposited $100). Extra deposits are ignored until the owner approves a higher cap with an authenticator code (`set-live-capital.sh`) | No automatic capital increases | Owner |
| 2026-12-07 | — | Owner asked to pivot from crypto to a US stock portfolio, accepting somewhat more risk, focused on volume breakouts with stop-losses; Stocks Protocol v1 pre-registered before any stock data was downloaded; existing rules (no leverage/shorting/derivatives, risk gate, trial registry, holdout once) carried over | Crypto too volatile; owner expects a bear market | Owner (brief) |
| 2026-12-07 | — | Stocks Protocol v1 executed on real data: 8 families, holdout opened once each; only idx_rsi2_v1 passed (low value: +1.3%/yr over T-bills); all breakout/momentum families REJECTED vs exposure-matched SPY | Evidence | Protocol |
| 2026-12-07 | D30 | Owner allowed options ("allow them") for the stock platform, amending P1 for derivatives. Scope as recorded: **defined-risk only**: buying calls (max loss = premium paid) and covered calls (selling calls against shares owned). No naked option selling, no margin, no short stock. Research and paper first; live use still needs the owner's explicit approval for a specific strategy version plus options risk limits (premium at risk per trade, total premium cap) approved with the authenticator. Historical option prices are not available to this project, so backtests are MODELED (Black-Scholes) until real option data is sourced | Owner wants more upside from breakouts | Owner |
