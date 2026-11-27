"""Language-model backends.

`GeminiLLM` calls Google Gemini over its REST API. `DemoLLM` needs no key: it returns
deterministic, clearly labelled placeholder work so the orchestration (planning,
concurrency, the shared board, streaming) can be explored without spending tokens.
`make_llm()` picks Gemini when GEMINI_API_KEY is set.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
from typing import Protocol

import httpx


class LLM(Protocol):
    name: str
    live: bool

    async def complete(self, system: str, prompt: str, *, json_mode: bool = False) -> str: ...


class GeminiLLM:
    live = True

    def __init__(self, api_key: str, model: str | None = None) -> None:
        self._key = api_key
        self.model = model or os.environ.get("OMNIAGENT_MODEL", "gemini-2.5-flash")
        # Separate quota: used when the main model is rate-limited.
        self.fallback = os.environ.get("OMNIAGENT_FALLBACK_MODEL", "gemini-flash-lite-latest")
        self.name = f"Gemini ({self.model})"

    async def complete(self, system: str, prompt: str, *, json_mode: bool = False) -> str:
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.4, **({"responseMimeType": "application/json"} if json_mode else {})},
        }
        async with httpx.AsyncClient(timeout=60) as client:
            for model in dict.fromkeys([self.model, self.fallback]):
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
                for attempt in range(3):
                    res = await client.post(url, json=body, headers={"x-goog-api-key": self._key})
                    if res.status_code == 200:
                        parts = res.json().get("candidates", [{}])[0].get("content", {}).get("parts", [])
                        return "".join(p.get("text", "") for p in parts).strip()
                    if res.status_code not in (429, 500, 503):
                        res.raise_for_status()
                    if attempt < 2:
                        await asyncio.sleep(_retry_delay(res, attempt))
                # this model stayed rate-limited/unavailable: try the fallback model
        raise RuntimeError("Gemini is rate-limited right now; try again in a minute")


class DemoLLM:
    """Keyless stand-in. Output is generated from the goal text, never presented as research."""

    live = False
    name = "Demo engine (no API key)"

    def __init__(self, delay: float = 0.8) -> None:
        self.delay = delay

    async def complete(self, system: str, prompt: str, *, json_mode: bool = False) -> str:
        goal = _extract(prompt, "GOAL") or "the goal"
        role = _extract(system, "ROLE") or "agent"
        # Vary the simulated latency a little per task so parallel agents finish in a natural order.
        jitter = int(hashlib.sha1(prompt.encode()).hexdigest(), 16) % 7 / 10
        await asyncio.sleep(self.delay + jitter)
        if json_mode:
            return json.dumps({"tasks": []})  # the planner falls back to its default plan
        return _DEMO_TEMPLATES.get(role, _DEMO_TEMPLATES["agent"]).format(goal=goal).strip()


def make_llm() -> LLM:
    key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    return GeminiLLM(key) if key else DemoLLM()


def _retry_delay(res: httpx.Response, attempt: int) -> float:
    """Honour the server's suggested wait (Retry-After or Gemini's retryDelay), capped at 20s."""
    try:
        if "retry-after" in res.headers:
            return min(float(res.headers["retry-after"]), 20.0)
        for d in res.json().get("error", {}).get("details", []):
            if "retryDelay" in d:
                return min(float(str(d["retryDelay"]).rstrip("s")), 20.0)
    except (ValueError, TypeError, json.JSONDecodeError):
        pass
    return 2.0 * (attempt + 1)


def _extract(text: str, label: str) -> str:
    m = re.search(rf"^{label}:\s*(.+)$", text, re.MULTILINE)
    return m.group(1).strip() if m else ""


_DEMO_TEMPLATES = {
    "researcher": """
_Demo output: set GEMINI_API_KEY for live research._

**Context to establish for "{goal}"**
- Who the outcome is for and what "done" looks like for them
- Existing approaches people already use, and where they fall short
- Constraints: time, budget, data access, compliance
- The two or three facts that would change the decision if they turned out differently
""",
    "analyst": """
_Demo output: set GEMINI_API_KEY for live analysis._

**Options for "{goal}"**
| Option | Effort | Risk | Payoff |
|---|---|---|---|
| Start small and iterate | Low | Low | Medium |
| Build the full solution up front | High | Medium | High |
| Reuse an existing tool | Low | Medium | Medium |

**Recommendation:** start small, measure, then expand what works.
""",
    "critic": """
_Demo output: set GEMINI_API_KEY for a live review._

**Risks and gaps**
1. Success criteria are not measurable yet; define one metric before starting.
2. The plan assumes data that may not be available; verify access first.
3. No owner is named for follow-up; assign one.
""",
    "writer": """
_Demo output: set GEMINI_API_KEY for a live report._

## Plan: {goal}
1. **Define success**: one measurable outcome and a deadline.
2. **Gather context**: confirm users, constraints and available data.
3. **Pilot**: run the smallest version that tests the riskiest assumption.
4. **Review**: compare results to the success metric, then expand or adjust.
""",
    "agent": "_Demo output._ Notes on {goal}.",
}
