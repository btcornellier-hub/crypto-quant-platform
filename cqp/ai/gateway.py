"""The only path from this platform to the Claude API. Enforces the owner's AI budget (decision D16), logs
every call's cost to the ai_costs ledger, uses prompt caching, and opts into server-side refusal
fallbacks. Tools passed in must be read-only or queue-only; this module never touches trading controls."""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import datetime, timezone

import anthropic

log = logging.getLogger("ai-gateway")

DEFAULT_MODEL = "claude-opus-5-5"
FALLBACK_BETA = "server-side-fallback-2026-07-01"
# USD per million tokens (list prices; cache writes ~1.25x input, cache reads ~0.1x input). Unknown models are
# charged at the most expensive known rate so the budget errs on the safe side.
PRICES = {
    "claude-opus-5-5": {"in": 4.00, "out": 20.00, "cache_read": 0.20, "cache_write": 5.00},
    "claude-opus-4-8": {"in": 5.00, "out": 25.00, "cache_read": 0.50, "cache_write": 6.25},
    "claude-opus-5": {"in": 5.00, "out": 25.00, "cache_read": 0.50, "cache_write": 6.25},
    "claude-sonnet-5-5": {"in": 2.00, "out": 10.00, "cache_read": 0.10, "cache_write": 2.50},
    "claude-haiku-5-5": {"in": 0.10, "out": 0.50, "cache_read": 0.01, "cache_write": 0.125},
}
WORST = {"in": 10.00, "out": 50.00, "cache_read": 1.00, "cache_write": 12.50}


class BudgetExceeded(RuntimeError):
    pass


@dataclass
class Turn:
    text: str
    cost_usd: float
    model: str
    stop_reason: str
    tool_calls: int


def cost_of(model: str, usage) -> float:
    p = PRICES.get(model, WORST)
    g = lambda k: int(getattr(usage, k, 0) or 0)
    return (g("input_tokens") * p["in"] + g("output_tokens") * p["out"] + g("cache_read_input_tokens") * p["cache_read"]
            + g("cache_creation_input_tokens") * p["cache_write"]) / 1_000_000


class Gateway:
    def __init__(self, conn, api_key: str, monthly_budget_usd: float, per_request_cap_usd: float = 0.50,
                 model: str = DEFAULT_MODEL, client=None):
        self.conn, self.budget, self.per_request_cap, self.model = conn, monthly_budget_usd, per_request_cap_usd, model
        self.client = client or anthropic.Anthropic(api_key=api_key, max_retries=2, timeout=120.0)

    def month_to_date(self) -> float:
        month0 = datetime.now(timezone.utc).date().replace(day=1)
        return float(self.conn.execute("SELECT coalesce(sum(usd),0) FROM ai_costs WHERE ts >= %s", (month0,)).fetchone()[0])

    def _record(self, task: str, response) -> float:
        usd = cost_of(response.model, response.usage)
        u = response.usage
        self.conn.execute("INSERT INTO ai_costs(task, model, input_tokens, output_tokens, cache_read_tokens, usd) "
                          "VALUES (%s,%s,%s,%s,%s,%s)",
                          (task, response.model, int(u.input_tokens or 0), int(u.output_tokens or 0),
                           int(getattr(u, "cache_read_input_tokens", 0) or 0), usd))
        return usd

    def run(self, task: str, system: str, messages: list, tools: list[dict], execute, effort: str = "low",
            max_tokens: int = 4000, max_iterations: int = 8) -> Turn:
        """Manual tool loop (so the budget is checked before EVERY model call and every call is costed).
        `execute(name, input) -> str` runs one tool. `messages` is extended in place."""
        spent, calls = 0.0, 0
        for _ in range(max_iterations):
            if self.month_to_date() >= self.budget:
                raise BudgetExceeded(f"monthly AI budget ${self.budget:.2f} reached")
            if spent >= self.per_request_cap:
                return Turn("I stopped to stay within the per-question AI budget. Try a narrower question.",
                            spent, self.model, "budget", calls)
            response = self.client.beta.messages.create(
                model=self.model, max_tokens=max_tokens,
                system=[{"type": "text", "text": system}],
                tools=tools, messages=messages,
                cache_control={"type": "ephemeral"},
                output_config={"effort": effort},
                betas=[FALLBACK_BETA], fallbacks="default",
            )
            spent += self._record(task, response)
            if response.stop_reason == "refusal":
                return Turn("I can't help with that request.", spent, response.model, "refusal", calls)
            messages.append({"role": "assistant", "content": response.content})
            if response.stop_reason == "pause_turn":
                continue
            tool_uses = [b for b in response.content if b.type == "tool_use"]
            if response.stop_reason != "tool_use" or not tool_uses:
                text = "\n".join(b.text for b in response.content if b.type == "text").strip()
                if response.stop_reason == "max_tokens":
                    text += "\n(answer cut short)"
                return Turn(text or "(no answer)", spent, response.model, response.stop_reason, calls)
            results = []
            for tu in tool_uses:
                calls += 1
                try:
                    out, err = execute(tu.name, tu.input or {}), False
                except Exception as e:                       # report tool failures to the model, don't crash
                    log.warning("tool %s failed: %s", tu.name, e)
                    out, err = f"Error: {e}", True
                results.append({"type": "tool_result", "tool_use_id": tu.id, "content": out, "is_error": err})
            messages.append({"role": "user", "content": results})
        return Turn("I ran out of steps for this question. Try asking something narrower.", spent, self.model,
                    "max_iterations", calls)


def tool_json(obj) -> str:
    return json.dumps(obj, sort_keys=True, default=str)
