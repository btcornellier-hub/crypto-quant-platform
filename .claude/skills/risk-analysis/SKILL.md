---
name: risk-analysis
description: Review, test or explain the crypto platform's risk engine (cqp/risk), approved limits (config/risk_limits.json), lock/halt events and resume procedures. Use for any question or change touching position sizing, loss limits, kill switches or risk approvals.
---
# Risk analysis

**Ground rules:** the risk engine is deterministic and owner-approved (docs/RISK_POLICY.md, decision D11). Never weaken a limit, relax a fail-closed check, or edit `config/risk_limits.json` without an explicit, logged owner decision. Any limits change also needs the owner's authenticator re-approval on the server.

**Procedure:**
1. Read `docs/RISK_POLICY.md`, then `cqp/risk/{limits,gate,policy,supervisor}.py`.
2. Every behaviour change must come with tests in `tests/test_risk_*.py`, and `tests/test_supervisor_integration.py` must pass (set `CQP_TEST_DSN`).
3. Explain impacts in plain English: what is blocked, when, and what the owner must do.
4. Record decisions in `docs/DECISION_LOG.md`.
