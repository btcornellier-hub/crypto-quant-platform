---
name: exchange-monitoring
description: Monitor exchange connectivity, data quality, fees, order reconciliation and API security for the crypto platform (Kraken primary, Coinbase public data). Use for exchange outages, data anomalies, key permissions or reconciliation questions.
---
# Exchange monitoring

**Health:**
- watchdog (`scripts/watchdog.sh`)
- risk supervisor modes (`scripts/risk.sh status`)
- RECONCILING means account state is unverified, so entries are blocked

**API keys (Phase 6):**
- trade + query only; no withdrawals or funding
- IP allow-listed
- a separate read-only key for the supervisor
- created by the owner on the server, never in chat

**Safety rule:** never assume an order failed because a response was interrupted. Re-query by order ID first.
