# Platform v2 — Audit, Architecture and Implementation Plan

*Prepared 2026-11-28 in response to the owner's "Autonomous Crypto Trading and Quantitative Research Agent" brief. Status: **proposal awaiting owner decisions** (see §11). No material changes have been implemented. Live trading is not enabled.*

Labels used throughout: **[MEASURED]** = computed from our data in this repo · **[VERIFY]** = from secondary sources or memory; confirm before relying on it · **[ESTIMATE]** = illustrative projection, not a forecast.

---

## 0. Executive summary

1. **What exists works and should be kept.** Freqtrade on a DigitalOcean server, paper-trading one strategy, with Telegram, a private dashboard, a watchdog and weekly reports. It is a sound execution core, and nothing needs rebuilding.
2. **What's missing is the "research operation" around it:**
   - an independent risk engine,
   - a persistent research database,
   - multi-strategy (champion/challenger) paper trading,
   - a validation pipeline the AI cannot game,
   - AI agents with strict budgets and read-only powers,
   - a Telegram management assistant with authenticated approvals.
3. **Three findings the owner should weigh before approving:**
   - **The proposed 3% stop / 6% target exit is cost-hostile on Kraken's retail fees.** On 2021–2026 hourly data, random entries with that bracket win 31–36% of the time. Break-even after taker fees needs about **51%**, or about **42%** with maker (limit) orders [MEASURED, §4.2]. Any strategy using it must add 15+ points of win rate. It stays a reference only, as the brief already says.
   - **At $1,000, operating costs exceed any plausible trading profit.** The proposed platform costs about **$45–60/month** [ESTIMATE], which is $540–720/year, or **54–72% of capital**. Phase 6 at $1,000 is a *proof-of-edge experiment funded as R&D*, not a profit centre. Performance must be judged in risk units (per-trade expectancy, R-multiples), not dollars.
   - **The 30% exposure cap fundamentally changes the current strategy.** TrendTwoSleeve v2 deploys up to about 99% of equity. Under the new limits it becomes a different strategy (v3) and needs fresh validation. Its backtest results do not transfer.
4. **Recommended approach:**
   - Keep Freqtrade as the execution engine. Run each strategy as its own paper "bot".
   - Add a separate deterministic risk supervisor with its own read-only exchange key.
   - Move all memory into PostgreSQL.
   - Add a sandboxed research runner that logs every experiment automatically.
   - Add AI agents (Claude API) that can only read data, submit experiments and write proposals. **The AI never holds exchange keys and can never approve anything.**

---

## 1. Audit of the existing system (as of 2026-11-28)

| Area | What exists | Assessment | Gaps / improvements |
|---|---|---|---|
| **Strategies** | `TrendTwoSleeve v2` (daily breakout trend-following, core + meme sleeves). Pre-registered, frozen, in paper since 2026-11-28 | Honest validation record in `TRIAL_LOG.md`. Out-of-sample: +70.5% vs BTC +75.6%, max DD 34% vs 53%, p≈0.39 (not significant) | Violates the proposed limits: positions 18.75%, exposure up to ~99%, stops −20%. One strategy only; no regime module beyond a BTC filter |
| **Source code / GitHub** | Private repo `btcornellier-hub/crypto-quant-platform`; ~500 lines (strategy, scripts, tools); docs and decision log | Clean history; no secrets committed (`.gitignore` blocks them) | **No automated tests, no CI**, no branch protection, no dependency scanning, no release tags/rollback procedure |
| **DigitalOcean** | 1 droplet `crypto-bot` (Ubuntu 24.04, 1 vCPU / 2 GB, SFO2), Docker, ufw firewall, fail2ban, unattended upgrades, Tailscale | Appropriate and cheap | Runs everything as root; SSH port 22 still open (rate-limited, password login disabled). 2 GB is too small for several bots plus Postgres. **Backups: confirm they were enabled** (the order summary screenshot didn't show them) |
| **Exchange integration** | Kraken via Freqtrade/ccxt, **public data only**. No exchange account or API key exists | Correct for the paper stage | No reconciliation logic of our own; no exchange-side stops (`stoploss_on_exchange: false`); no idempotent client order IDs (see §7) |
| **Market data** | Live: Kraken public API. Historical: Binance public archive (USDT pairs as a proxy for Kraken USD) | Adequate for research | No cross-source validation or stale-data monitor; proxy data introduces small basis differences; **no point-in-time asset universe** (survivorship bias risk for altcoins) |
| **Telegram** | Freqtrade's built-in bot `@btc_trend_paper_bot`: trade alerts, `/status`, `/profit`, `/stopentry`; watchdog alerts; Monday report | Works; restricted to the owner's chat ID | No natural language; no authenticated approvals; token was exposed once (rotated); **owner should enable Telegram 2-step verification** |
| **Risk controls** | Inside the strategy and Freqtrade: per-trade stops, meme cap, Freqtrade "protections" (cooldown, stop-loss guard, 15% weekly drawdown pause) | Reasonable for paper | **Not independent.** They live in the same process as the strategy. No daily/weekly loss limits on account equity, no high-water-mark kill switch, no manual-restart latch, no exchange-truth reconciliation |
| **Database / memory** | Freqtrade SQLite file per bot on the server; docs in Git | Freqtrade already records entry/exit times and prices, tags, fees and max/min price during each trade (MFE/MAE basis) | No research journal, market-context snapshots, experiment registry or proposals table. No off-server database backup. The AI has no memory store |
| **AI integrations** | **None.** $0 AI spend | Nothing to secure yet | Everything in brief §§5, 6, 13 and 15 is new work |
| **Backtesting / paper** | Freqtrade backtester; `tools/benchmarks.py`; manual trial log; one paper bot | Good foundation | No walk-forward automation, Monte Carlo, deflated Sharpe, regime breakdown, automatic trial logging, or multi-strategy paper |
| **Skills / instructions** | `CLAUDE.md` (project rules for AI assistants) | Good guardrails | No `.claude/skills/`; no runtime agent prompts |
| **Security** | Secrets only on the server (`chmod 600`); dashboard private via Tailscale; read-only deploy key | Good baseline | Root everywhere; no audit log; no secret scanning; no approval authentication; Telegram token exposure history |
| **Costs today** | Droplet $12 + backups ≈$2.40 (if enabled) ≈ **$14.40/mo**; all other services $0 | — | — |

**Monitoring added this session** (keep): `scripts/watchdog.sh` (every 5 minutes, Telegram alerts plus Healthchecks.io) and `scripts/weekly-report.sh`.

---

## 2. Proposed architecture

```
 DigitalOcean droplet "crypto-bot" (upgrade to 2 vCPU / 4 GB) — Docker Compose, Tailscale-only access
 ┌───────────────────────────────────────────────────────────────────────────────────────────────┐
 │  EXECUTION (deterministic)                         RESEARCH (sandboxed; no exchange keys)     │
 │  ┌──────────────────────┐  ┌──────────────────┐    ┌───────────────────────────────────────┐  │
 │  │ freqtrade-champion   │  │ freqtrade-chal-1 │…   │ research-runner: backtests, walk-     │  │
 │  │ (paper → live later) │  │ freqtrade-chal-N │    │ forward, Monte Carlo; EVERY run       │  │
 │  │ strategies import    │  │ (paper only)     │    │ auto-logged to the experiment registry│  │
 │  │ the RiskGate library │  └──────────────────┘    └───────────────────────────────────────┘  │
 │  └─────────┬────────────┘                                                                     │
 │            │ REST API (localhost)                  AI LAYER (Claude API; budget-capped)       │
 │  ┌─────────▼──────────────────────────────┐        ┌───────────────────────────────────────┐  │
 │  │ RISK SUPERVISOR (deterministic Python) │        │ ai-gateway: model routing, prompt     │  │
 │  │ own READ-ONLY exchange key; computes   │        │ caching, $ budget per task, cost log  │  │
 │  │ equity from exchange truth; enforces   │        │ agents: research · performance ·      │  │
 │  │ daily/weekly/HWM limits; halts bots;   │        │ reporting · telegram-assistant        │  │
 │  │ HALT latch needs TOTP approval         │        │ tools = read DB, submit experiment,   │  │
 │  └─────────┬──────────────────────────────┘        │ write journal, create PROPOSAL only   │  │
 │            │                                       └───────────────────────────────────────┘  │
 │  ┌─────────▼────────────┐  ┌───────────────────────┐  ┌───────────────────────────────────┐   │
 │  │ market-monitor       │  │ PostgreSQL            │  │ telegram: bot A = alerts/emergency │   │
 │  │ Kraken + Coinbase    │─►│ trades (Freqtrade),   │◄─│ (deterministic); bot B = assistant │   │
 │  │ public data, regime, │  │ journal, experiments, │  │ (natural language, read-only +     │   │
 │  │ stale-data checks    │  │ proposals, approvals, │  │ proposals; approvals need TOTP)    │   │
 │  └──────────────────────┘  │ audit log, AI costs   │  └───────────────────────────────────┘   │
 │                            └──────────┬────────────┘                                         │
 └───────────────────────────────────────┼───────────────────────────────────────────────────────┘
          nightly encrypted dump ────────┘──► off-site storage (DO Spaces / Backblaze)
          nightly summary export ───────────► private repo `crypto-quant-data` (for Claude Code sessions)
          code ◄── GitHub `crypto-quant-platform` (read-only deploy key; deploy by tagged release)
```

### Key design decisions
- **Keep Freqtrade, one container per strategy.** Freqtrade runs one strategy per bot. Each challenger gets its own paper bot with its own simulated account, giving true like-for-like comparison on live data. The champion runs the same code that would trade live.
- **Risk is enforced in two independent layers:**
  1. **RiskGate library** (pre-trade). Every strategy must inherit from a base class whose sizing and entry-confirmation hooks call RiskGate: volatility/stop-distance sizing, position cap, exposure cap, trade frequency, liquidity and spread checks, and the halt flag. A CI test fails any strategy that bypasses it.
  2. **Risk supervisor** (post-trade, exchange truth). A separate process with its own **read-only** exchange key. It computes equity (cash plus positions marked at the bid, net of estimated exit costs) and enforces the account limits. On a breach it calls Freqtrade's API to block entries or exit positions, and as a last resort stops the container. It writes a persistent HALT latch that only a TOTP-authenticated owner command can clear.
  - *Before live trading*, we evaluate adding a third layer: an order proxy that blocks oversized orders at the network level.
- **AI is advisory only.** Agents have no exchange credentials and no write access to configuration or code, and cannot call approval endpoints. Their outputs are journal entries, experiment requests (run by the deterministic runner) and **proposals**. Implementing an approved proposal still goes through Git → CI → tagged release → manual deploy.
- **Hosting the AI agents.** The research agent needs tools that read our private database and run our backtester on the droplet. I recommend a **self-hosted agent loop** (Claude Messages API with tool use) on the droplet, so data stays local and spend is hard-capped in our code. The alternative is Anthropic's **Managed Agents** (beta): Anthropic hosts the agent loop and a sandbox, billed per session runtime on top of tokens, with session history retained until deleted. Our tools would still have to run on the droplet, so it adds complexity here. *Owner decision D15.*
- **Two Telegram bots.** Freqtrade's bot (alerts and emergency commands) stays deterministic and separate. A second "assistant" bot handles natural language. Only one program can read a bot's messages, and isolating the AI from the emergency channel is safer anyway.

### 2.1 Exchange comparison (US-based trader, Florida)

| Criterion | Kraken Pro | Coinbase Advanced |
|---|---|---|
| Works with our execution engine (Freqtrade) | **Yes**: officially supported (verified in source code) | **No**: not on Freqtrade's supported list; would need custom execution code |
| Entry-tier spot fees | 0.40% maker / 0.80% taker (July 2026 tiers; can qualify by volume *or* assets held) [VERIFY] | Reported 0.50% maker / 0.90% taker for US after Sept 2026 [VERIFY]; some accounts report higher |
| Florida availability | Yes (Kraken excludes only ME and NY) | Yes |
| Coin selection (USD pairs) | ~600+ USD pairs online [MEASURED 2026-11-25]; includes the major meme coins | Broad; strong in US-listed majors [VERIFY specific coins] |
| Liquidity (BTC/ETH USD) | Deep; BTC/USD spread ~0 bps at check [MEASURED] | Among the deepest US venues |
| Historical data via API | Only ~720 recent candles; full trade archives downloadable | Candles paginated (300 per request), long history |
| API security controls | Granular key permissions, IP allow-list, no-withdraw keys [VERIFY global settings lock] | Scoped CDP keys, IP allow-list, portfolio-scoped keys [VERIFY] |
| Idempotent orders | Client order IDs supported [VERIFY in ccxt/Freqtrade] | `client_order_id` required on order creation [VERIFY] |

**Recommendation:**
- **Execute on Kraken.** It works with our engine and has lower entry fees.
- **Use Coinbase as a public data source** for cross-checking prices and longer history. No account needed.
- The exchange layer goes through an adapter (ccxt), so adding Coinbase or others later is configuration plus testing, not a rewrite.

---

## 3. Missing capabilities (prioritized)

| # | Capability | Phase |
|---|---|---|
| 1 | PostgreSQL with schema: trades + context, journal, experiments, proposals, approvals, audit log, AI cost ledger | 1 |
| 2 | Independent risk supervisor + RiskGate library + HALT latch + TOTP approvals | 1 |
| 3 | Tests and CI (GitHub Actions), branch protection, secret scanning, tagged releases, rollback script | 1 |
| 4 | Encrypted off-site DB backups + a tested restore | 1 |
| 5 | Server hardening: non-root ops user, close public SSH (Tailscale SSH only), container hardening | 1 |
| 6 | Market monitor: multi-source prices, stale/outlier checks, regime classifier, liquidity/spread snapshots | 2 |
| 7 | Exchange abstraction + reconciliation service (balances/orders/positions vs bot records) | 2 |
| 8 | Realistic simulated execution: spread, slippage model, partial fills, latency, order minimums | 2 |
| 9 | Strategy framework: base class + six candidate families (§5) as pre-registered specs | 3 |
| 10 | Validation pipeline: walk-forward, locked holdout, Monte Carlo, sensitivity, stress, regime split, deflated Sharpe / PBO, automatic trial registry | 3 |
| 11 | Champion/challenger orchestration: N paper bots, scorecard, promotion recommendations | 3–4 |
| 12 | Trade-context journaling (indicators, regime, liquidity, MFE/MAE, expected vs actual) | 4 |
| 13 | Research and performance agents with budgets; "rejected ideas" memory with reconsider-if conditions | 4 |
| 14 | Sentiment / emerging-token data (paper only, manipulation filters) | 4 (late) |
| 15 | Telegram assistant (natural language Q&A, research requests, authenticated approvals) | 5 |
| 16 | Daily and expanded weekly reports (live / paper / backtest / hypothetical clearly labeled) | 5 |
| 17 | Live connection: Kraken account, scoped keys, exchange-side stops, small-capital pilot | 6 |
| 18 | Capacity and scaling analysis (market impact, liquidity, strategy capacity) | 7 |
| 19 | Claude Code skills (`.claude/skills/`) for the ten listed disciplines | 1–5, built alongside each capability |

---

## 4. Review of the proposed financial safeguards

### 4.1 Parameter-by-parameter

| Proposed | Verdict | Recommendation |
|---|---|---|
| Capital $1,000 | OK for proof-of-edge | Accept. Judge results in % and R-multiples, not dollars (§0) |
| Max position 10% | OK | Accept as a hard cap; actual size usually smaller (risk-based) |
| Max exposure 30% | OK, very conservative | Accept. Expect a low-return profile: a strategy can capture at most ~30% of market moves |
| Max planned loss 0.3% per trade | OK, but **must include costs** | Size = 0.3% × equity ÷ (stop distance + round-trip fees + slippage allowance). With a 3% stop and taker fees that is **≈6.5% of equity, not 10%**, i.e. ~$65 positions at $1,000 |
| Reference stop 3% / target 6% | **Cost-hostile** (§4.2) | Keep as the reference only. Default to volatility-based stops (e.g. a multiple of ATR) and require each strategy to prove its exits after costs |
| Daily loss 2% | OK | Breach → block new entries until 00:00 UTC; existing positions keep their stops. Auto-resets |
| Weekly loss 5% | OK | Breach → block entries; reduce open exposure by half (approved procedure); **manual TOTP resume** |
| Drawdown 10% from high-water mark | OK | Breach → exit all positions with protected limit orders (market after a timeout); full HALT; manual TOTP resume plus a written incident note |
| No leverage / margin / futures / deposits / withdrawals / auto capital increase / martingale | Essential | Enforced by: spot-only account, API key permissions (no withdraw, no funding), RiskGate rejects any position increase on a losing trade, and a CI rule against averaging-down code |

**Loss measurement:** limits use **realized + unrealized** P&L on account equity, recomputed every minute from exchange balances and conservative bid prices.

**Additional limits I recommend:**
- maximum 6 new entries per day
- maximum spread 0.5% at entry
- position ≤ 0.5% of the pair's 24-hour volume
- reject entries if data is more than 5 minutes stale
- pause on a >15% one-hour move (flash-crash guard)
- at most 3 correlated positions (e.g. several memes at once)

**Limits can be exceeded.** Gaps, flash crashes and exchange outages can push losses past every threshold above. At 30% maximum exposure, an instant 50% crash across all held coins costs about 15% of equity, against a 10% limit. Exchange-side stop orders (enabled for live) reduce but don't eliminate this. Accept it explicitly, or lower exposure further (decision D12).

### 4.2 Why the 3% / 6% bracket is a problem [MEASURED]
4,000 random entries per coin on hourly data from 2021 to October 2026; first touch of +6% or −3% (stop assumed first if both occur within the same hour):

| Coin | Win rate | Median time to exit | Net expectancy/trade, taker fees (0.8%/side) | Maker fees (0.4%/side) |
|---|---|---|---|---|
| BTC | 35.7% | 52 h | −1.39% | −0.59% |
| ETH | 35.6% | 30 h | −1.40% | −0.60% |
| SOL | 32.7% | 15 h | −1.65% | −0.85% |
| DOGE | 30.9% | 17 h | −1.82% | −1.02% |

**What it means:**
- **Break-even win rate:** about **51%** with taker fees, about **42%** with maker fees.
- **Too much churn:** positions close within 1–2 days, so this exit style implies frequent trading, the pattern our trial v1 already showed loses to fees.
- **Two levers dominate:** (a) maker (limit) orders, and (b) wider, volatility-scaled exits on lower-frequency strategies.

*Fee figures are Kraken Tier 1 as reported in July 2026 [VERIFY in account].*

---

## 5. Recommended initial strategy candidates

All are pre-registered before testing. All are spot long-only, with risk handled by RiskGate. Ranked by prior evidence and cost-survivability:

| Rank | Family | Hypothesis / rationale | Main risk |
|---|---|---|---|
| 1 | **Trend following, regime-gated** (v3 of the current strategy, resized to the new limits) | Documented time-series momentum; holds cash in bear regimes | Few trades → slow statistical evidence |
| 2 | **Relative strength rotation** (weekly, top-k of a liquid universe vs BTC) | Cross-sectional momentum in crypto | Survivorship bias, so it needs a point-in-time universe |
| 3 | **Volatility-compression breakout** (squeeze, then expansion, daily/4h) | Volatility clustering | Overlaps with trend; whipsaws |
| 4 | **Volume-confirmed breakout** | Abnormal volume precedes moves | Fake volume on small coins; liquidity filters required |
| 5 | **Mean reversion in range regimes** (only when the regime is "sideways") | Short-term reversal in ranges | Fees; works only with maker orders and the regime filter |
| 6 | **Regime classifier** (a filter, not a strategy) | Strategy selection plus "stay in cash" | Overfitting the classifier |
| 7 | **Sentiment / emerging tokens** (paper only; quarantined) | Attention precedes flows | Manipulation, pump-and-dump, rug pulls; costly data (X API) [VERIFY]. Start with free sources (news aggregators, Reddit, DEX Screener) and treat all text as untrusted data |
| — | Additional families the research agent may propose | Must cite a rationale, a pre-registered spec and a trial budget | — |

**Disposition of TrendTwoSleeve v2:**
- Keep it running unchanged in paper as a **reference challenger**. It costs nothing and gives plumbing evidence.
- It is **not eligible for live trading** under the new limits.
- Its successor is family 1 (v3).

---

## 6. Strategy research and validation framework

**Pipeline** (each gate is automatic and logged; the AI can request runs but cannot skip gates or pick data):

1. **Hypothesis** → journal entry: rationale, expected mechanism, prior evidence, and *reconsider-if* conditions if later rejected.
2. **Pre-registration** → a spec file (rules, parameter ranges, universe, timeframe) committed before any test. Gets a hash.
3. **Fixed data splits defined in config, not chosen per experiment:**
   - development: start → 2022-12-31
   - validation (walk-forward): 2023-01-01 → 2025-06-30
   - locked holdout: 2025-07-01 → present
   - The holdout is opened **once per strategy version** by the runner, which records the opening. The holdout boundary rolls forward each January.
   - *Note: v2 already consumed 2024–2026 as out-of-sample. New strategies get the stricter split above, and the v2 overlap is documented.*
4. **Cost model:**
   - Kraken fee tier; maker/taker mix; measured spread by coin and time of day
   - slippage as a function of order size versus volume
   - partial fills and missed limit fills
   - one-bar delay; exchange order minimums
5. **Tests:**
   - walk-forward (rolling re-fit, out-of-sample stitched)
   - parameter-sensitivity heat map: require a *plateau*, not a peak
   - stress at 1.5× / 2× / 3× costs and delayed execution
   - Monte Carlo: trade-order reshuffle plus block bootstrap of returns → distribution of drawdown and return
   - regime breakdown: bull / bear / sideways / high-volatility (labels from the regime classifier, fixed before testing)
6. **Multiple-testing control:**
   - every run is counted in the trial registry (written by the runner itself, so it can't be skipped)
   - Deflated Sharpe Ratio uses the family's trial count
   - Probability of Backtest Overfitting (combinatorially symmetric cross-validation) for parameter-heavy strategies
   - each family has a **trial budget** (e.g. 50 runs); exceeding it requires owner approval
7. **Scorecard** — all metrics from brief §8, plus:
   - expectancy in R
   - confidence intervals
   - capital utilization
   - comparison with BTC, ETH, cash and the champion, all net of costs
8. **Paper challenger** — runs on live data alongside the champion with identical risk rules.
9. **Promotion recommendation** — produced by the performance agent from deterministic metrics. Owner decides.

**Memory rule.** A rejected idea is stored with its reason and its *reconsider-if* conditions. The research agent must query the rejected-ideas table before proposing, and re-testing needs new evidence cited.

**No reactive changes.** Short losing streaks are compared with the Monte Carlo distribution. Only results outside the expected range trigger a review, and a review never changes parameters automatically.

---

## 7. Operational safeguards (summary of design)

| Hazard | Control |
|---|---|
| Duplicate orders | Freqtrade's single-writer database + order-ID tracking; the supervisor checks open orders against bot records each minute; client order IDs where Kraken supports them [VERIFY Kraken `cl_ord_id` support in ccxt/Freqtrade] |
| Interrupted API responses | Never assume failure: re-query order status by ID / client ID before any retry (verified in tests with a mock exchange) |
| Unknown state (balances/orders unclear) | Supervisor sets `RECONCILING`; RiskGate blocks new entries until reconciliation passes |
| Stale or bad data | Freshness < 5 min; cross-source deviation < 1%; outlier filter; otherwise block entries |
| Rate limits | ccxt rate limiter; supervisor polling budget; back-off with jitter |
| Restarts | Docker restart policies; reconciliation on startup; HALT latch persists in the database |
| Partial fills | Positions tracked by filled quantity; unfilled remainder cancelled after timeout; sizing re-checked |
| Excess frequency / abnormal behaviour | Daily entry cap; anomaly detector (orders per hour, size outliers) → HALT |
| Insufficient liquidity | Spread, volume and depth checks pre-trade |
| Database corruption | Postgres with write-ahead logging; nightly encrypted dumps; monthly restore test |
| Compromised credentials | Scoped keys (no withdraw/funding), IP allow-list, separate read-only supervisor key, rotation procedure, Kraken global settings lock [VERIFY] |
| Prompt injection via news/social | External text is data only; the AI has no tools that act; outputs are proposals; human approval required |
| Emergency stop | Telegram bot A `/stopentry` (immediate), dashboard stop, `HALT` command with TOTP, and revoking the exchange key in Kraken |

---

## 8. Estimated monthly operating costs [ESTIMATE]

| Item | Now | Proposed | Notes |
|---|---|---|---|
| Droplet | $12 | **$24** | 2 vCPU / 4 GB for 3–5 paper bots + Postgres + research runner [VERIFY price] |
| Droplet backups | $2.40 | $4.80 | 20% of droplet price |
| Off-site DB backup storage | $0 | $0–5 | Backblaze B2 ≈ cents at our size; DO Spaces $5 minimum [VERIFY] |
| Telegram, Tailscale, Healthchecks, GitHub (incl. Actions free tier) | $0 | $0 | Free tiers sufficient |
| Market data | $0 | $0 | Public exchange APIs; paid sentiment data **not** included |
| **AI (Claude API)** | $0 | **$15–30**, hard-capped | See breakdown below |
| Kraken trading fees | — | Variable | Counted in strategy P&L |
| Crypto tax software (Phase 6) | — | ~$5–15/mo equivalent | e.g. Koinly/CoinTracker annual plans [VERIFY] |
| **Total** | **≈$14** | **≈$45–60/mo** | |

**AI breakdown** (Claude API list prices: Opus 5.5 $4/$20 per million input/output tokens; Haiku 5.5 $0.10/$0.50; cache reads Opus $0.20; Message Batches 50% off):

| Workload | Assumption | All on Opus 5.5 | Tiered (owner's choice) |
|---|---|---|---|
| Telegram assistant | ~10 questions/day, ~8K tokens context, ~800 output | ~$8–14 | ~$0.50 on Haiku 5.5 |
| Daily report narrative | 30/mo × 10K in / 1.5K out | ~$2 | ~$1 via Batch |
| Weekly performance analysis | 4/mo, agentic, ~5 turns | ~$6 | ~$3 via Batch where possible |
| Research agent | ~10 tasks/mo × ~20 tool turns | ~$15–30 | Same model, capped |

Backtests themselves use server CPU, not AI tokens. **The budget is enforced in code** by an ai-gateway with per-task and monthly caps (e.g. $25/month). When the cap is hit, agents pause and deterministic reports continue. Model choice per task is the owner's decision (D16). My default recommendation is Opus 5.5 for research and analysis, with the option to use Haiku 5.5 for routine chat.

---

## 9. Security recommendations

1. **Accounts**
   - 2FA everywhere (GitHub, DigitalOcean, Google/Tailscale, Kraken with a hardware key if possible, **Telegram 2-step verification**)
   - Keep this platform completely separate from NEXGEN/JobNimbus accounts, projects and API keys
2. **GitHub**
   - Branch protection on `main` (pull request + passing CI required)
   - Secret scanning (gitleaks) and Dependabot
   - Tagged releases; the server deploys only tags
3. **Server**
   - Non-root operations user
   - Close public SSH and use Tailscale SSH
   - Containers run as non-root with read-only filesystems where possible
   - Research and AI containers get **no exchange keys and no Telegram bot-A token**
   - Monthly image updates with changelog review
4. **Secrets**
   - Root-only files injected as Docker secrets; never in Git, chat or logs
   - Rotation runbook
   - The two dashboard passwords exposed in screenshots have both been rotated
5. **Exchange (Phase 6)**
   - Trading key: query + create/cancel orders only; withdrawals and funding disabled; IP allow-listed to the droplet
   - Supervisor key: query only
   - Withdrawal address allow-list locked
6. **Approvals**
   - Telegram commands that change risk or deploy require a **6-digit authenticator (TOTP) code**
   - The AI assistant cannot issue them
   - Every approval is written to an append-only audit table
7. **Data from the internet is untrusted.** Never executed or followed as instructions; stored with its source; summarized by the AI without tools that act.

---

## 10. Phased implementation plan

Durations assume my build time plus your setup steps. Calendar time depends on your availability.

| Phase | Deliverables | Exit criteria | Your actions |
|---|---|---|---|
| **1. Infrastructure, security, memory, risk** (≈2–3 wks) | Droplet resize; Postgres (Freqtrade moved onto it); schema; backups + restore test; CI/tests/branch protection; non-root + Tailscale SSH; RiskGate library + risk supervisor (paper mode, using the paper bot's simulated balances); HALT latch + TOTP; audit log; skills scaffolding | Risk tests pass for every rule; drills (daily/weekly/HWM breach, stale data, restart) pass on paper; restore test passes | Approve resize (+$12/mo); enable GitHub branch protection; set up an authenticator entry for TOTP; enable Telegram 2-step verification; confirm droplet backups |
| **2. Market data, exchange integration, simulated execution** (≈2 wks) | Market monitor (Kraken + Coinbase public data); data-quality checks; regime classifier v0; reconciliation service against the paper bots; realistic fill simulator; point-in-time universe | 7 days of clean data with alerts tested; simulator calibrated to observed spreads | None (public data only) |
| **3. Strategies, backtesting, paper** (≈3–4 wks + ongoing) | Strategy base class; pre-registered specs for families 1–6; validation pipeline (§6); scorecard; champion + 3–4 challenger paper bots | Every candidate has a full validation report; passing ones run in paper | Review the specs (plain-English summaries) |
| **4. Learning, research agents, champion/challenger** (≈3–4 wks) | Trade-context journal; performance agent; research agent with tools and budget; rejected-ideas memory; promotion recommendations; sentiment data (paper, quarantined) | Agents produce weekly findings within budget; zero agent actions outside allowed tools (audited) | Create Anthropic API key (entered on the server); approve the AI budget |
| **5. Telegram management + reporting** (≈2–3 wks) | Assistant bot B (natural language Q&A, research requests); TOTP approvals; daily and weekly reports per brief §14 | All 13 example questions answered correctly from data; approval flow tested | Create bot B via BotFather; test approvals |
| **6. Controlled live trading** (≥ 3 months from now) | Kraken account + scoped keys; exchange-side stops; live champion with $1,000 under all limits | Meets **all** §10.1 criteria, plus your written approval | Open and verify Kraken; fund $1,000; create keys on the server via guided prompt |
| **7. Research, optimization, scaling** (ongoing) | Capacity analysis; capital recommendations (never automatic) | Per §10.1 scaling rules | Decisions only |

### 10.1 Objective criteria for moving from paper to live (all required)

**A. Platform readiness**
1. ≥30 consecutive days of paper operation on the final Phase 1–5 stack; watchdog uptime ≥99.5%.
2. Zero unexplained reconciliation mismatches; zero risk-rule violations; zero agent actions outside permitted tools.
3. All drills logged: daily/weekly/drawdown breaches, HALT + TOTP resume, stale data, exchange outage simulation, server reboot mid-trade, backup restore.
4. CI green; RiskGate test coverage of 100% of rules.

**B. Strategy readiness (the specific version proposed)**
1. Pre-registered; trial count recorded; trial budget not exceeded.
2. Walk-forward and holdout net expectancy > 0 at **1.5× modeled costs**.
3. Statistical support: Deflated Sharpe probability ≥ 0.90 **or** bootstrap 90% confidence interval of per-trade expectancy entirely above zero. A minimum of 100 out-of-sample trades, or a documented exception for low-frequency strategies with strong economic rationale.
4. Not dependent on one regime, or regime-gating validated out-of-sample.
5. Paper: ≥60 days **and** ≥30 closed trades (whichever is later). Realized expectancy, drawdown and slippage inside the backtest's 90% Monte Carlo band; fees and slippage ≤ modeled.
6. Beats cash after costs; risk-adjusted (Sortino, max drawdown) not materially worse than BTC buy-and-hold over the same window.

**C. Owner approval** — written, logged, naming the strategy version and capital limit.

**Scaling rule (Phase 7):** capital increases only in steps (e.g. $1,000 → $2,500 → $5,000), each after ≥90 live days meeting B5 on live data, with a capacity check. Never automatic.

**A realistic warning.** Low-frequency strategies may take many months to reach 30 paper trades. Speed of evidence is a genuine constraint, not a problem to engineer around by trading more often.

---

## 11. Decisions requested from the owner

| ID | Decision | My recommendation |
|---|---|---|
| D11 | Approve the risk parameters in §4.1, including the cost-inclusive sizing and the breach procedures | Approve as written |
| D12 | Accept that gap/crash losses can exceed limits at 30% exposure, or lower exposure | Accept 30% for paper; revisit before live |
| D13 | Keep v2 running as a reference challenger (ineligible for live) | Yes |
| D14 | Resize the droplet to 4 GB (+≈$12/mo) at the start of Phase 1 | Yes |
| D15 | Host AI agents self-hosted on the droplet (Messages API) vs Anthropic Managed Agents | Self-hosted |
| D16 | AI model policy and monthly AI budget cap | Opus 5.5 for research/analysis; owner's choice whether to use Haiku 5.5 for routine chat; cap $25/mo |
| D17 | Classify established meme coins (DOGE, SHIB, PEPE…) as "volatile listed assets" eligible for challengers, while new/emerging tokens stay quarantined in paper | Yes |
| D18 | Approve Phase 1 to begin | Yes, after D11–D17 |

## 12. Sources
- Freqtrade 2026.10 supported-exchange list: verified in the package source code (Coinbase not supported; Kraken supported).
- Kraken Pro fee tiers (July 2026): https://blog.kraken.com/product/pro/new-kraken-pro-fee-tiers [VERIFY in account].
- Coinbase Advanced fee reports (Sept 2026): https://help.coinbase.com/en/coinbase/trading-and-funding/advanced-trade/advanced-trade-fees [VERIFY].
- Claude API pricing: Anthropic model table (cached 2026-11-03).
- Methods: Bailey & López de Prado, *The Deflated Sharpe Ratio* (2014); Bailey et al., *The Probability of Backtest Overfitting* (2017).
