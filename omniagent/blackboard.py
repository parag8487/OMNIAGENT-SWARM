"""The shared context board.

Every agent reads the board before it works and posts its result to it afterwards, so
agents running in parallel build on each other instead of repeating the same work.
Access is guarded by an asyncio lock because tasks finish concurrently.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass


@dataclass(frozen=True)
class Entry:
    task_id: str
    role: str
    title: str
    content: str
    at: float


class Blackboard:
    def __init__(self, goal: str) -> None:
        self.goal = goal
        self._entries: list[Entry] = []
        self._lock = asyncio.Lock()

    async def post(self, task_id: str, role: str, title: str, content: str) -> Entry:
        entry = Entry(task_id, role, title, content.strip(), time.time())
        async with self._lock:
            self._entries.append(entry)
        return entry

    async def snapshot(self) -> list[Entry]:
        async with self._lock:
            return list(self._entries)

    async def context_for(self, task_id: str, depends_on: list[str], limit: int = 6000) -> str:
        """Context handed to an agent: its dependencies in full, everything else summarised.

        Dependencies come first because the agent must build on them; other teammates'
        work is included (shortened) so the agent can avoid repeating it.
        """
        entries = await self.snapshot()
        deps = [e for e in entries if e.task_id in depends_on]
        others = [e for e in entries if e.task_id not in depends_on and e.task_id != task_id]
        parts = [f"### {e.title} ({e.role})\n{e.content}" for e in deps]
        parts += [f"### {e.title} ({e.role}, summary)\n{e.content[:400]}" for e in others]
        text = "\n\n".join(parts)
        return text[:limit] if text else "(nothing posted yet)"
