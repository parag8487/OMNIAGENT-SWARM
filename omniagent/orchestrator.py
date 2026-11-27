"""Planner + concurrent scheduler.

1. The planner turns a goal into a small task graph (which specialist does what, and what
   each task depends on). A model-written plan is validated; anything malformed falls back
   to a sensible default graph.
2. The scheduler starts every task whose dependencies are done, runs them concurrently,
   and posts each result to the shared board so later tasks build on it.
3. Everything that happens is yielded as an event, which the API streams to the dashboard.
"""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import AsyncIterator
from typing import Any

from .blackboard import Blackboard
from .llm import LLM
from .models import ROLE_BRIEFS, Plan, Role, Task, TaskStatus

MAX_TASKS = 7
Event = dict[str, Any]


def default_plan(goal: str) -> Plan:
    """Research and analysis run in parallel, the critic reviews both, the writer synthesises."""
    return Plan(
        goal=goal,
        tasks=[
            Task("research", Role.RESEARCHER, "Gather context", "Establish the facts and context the goal depends on."),
            Task("analysis", Role.ANALYST, "Compare approaches", "Lay out the realistic options and their trade-offs."),
            Task("review", Role.CRITIC, "Stress-test the findings", "Find risks, gaps and weak assumptions in the work so far.", ["research", "analysis"]),
            Task("report", Role.WRITER, "Write the final plan", "Combine everything into one clear, actionable deliverable.", ["research", "analysis", "review"]),
        ],
    )


PLANNER_SYSTEM = """ROLE: planner
You split a goal into 3-7 tasks for a team of specialist agents.
Available roles: {roles}
Rules:
- Tasks that do not depend on each other must have no dependency between them, so they run in parallel.
- The last task must use the "writer" role and depend on every other task.
- Respond with JSON only: {{"tasks": [{{"id": "short-id", "role": "<role>", "title": "...", "instructions": "...", "depends_on": ["id", ...]}}]}}"""


async def make_plan(llm: LLM, goal: str) -> tuple[Plan, bool]:
    """Return (plan, planned_by_model). Falls back to the default plan on any problem."""
    roles = "; ".join(f"{r.value}: {b}" for r, b in ROLE_BRIEFS.items())
    try:
        raw = await llm.complete(PLANNER_SYSTEM.format(roles=roles), f"GOAL: {goal}", json_mode=True)
        data = json.loads(raw)
        tasks = [
            Task(
                id=str(t["id"])[:40],
                role=Role(t["role"]),
                title=str(t["title"])[:120],
                instructions=str(t["instructions"])[:600],
                depends_on=[str(d) for d in t.get("depends_on", [])],
            )
            for t in data.get("tasks", [])[:MAX_TASKS]
        ]
        if len(tasks) < 2 or tasks[-1].role is not Role.WRITER:
            raise ValueError("plan too small or missing a final writer task")
        plan = Plan(goal, tasks)
        plan.validate()
        return plan, True
    except Exception:  # noqa: BLE001 - any bad plan means: use the safe default
        return default_plan(goal), False


AGENT_SYSTEM = """ROLE: {role}
You are the {role} on a small team of AI agents working toward one goal. {brief}
Your teammates' work is on the shared board below. Build on it and do not repeat it.
Be concrete and concise (under 250 words). Use Markdown."""


async def run_task(llm: LLM, board: Blackboard, task: Task) -> str:
    context = await board.context_for(task.id, task.depends_on)
    prompt = (
        f"GOAL: {board.goal}\n"
        f"YOUR TASK: {task.title}: {task.instructions}\n\n"
        f"SHARED BOARD:\n{context}"
    )
    return await llm.complete(AGENT_SYSTEM.format(role=task.role.value, brief=ROLE_BRIEFS[task.role]), prompt)


async def run(llm: LLM, goal: str) -> AsyncIterator[Event]:
    started = time.time()
    yield {"type": "run.started", "goal": goal, "engine": llm.name, "live": llm.live}

    plan, by_model = await make_plan(llm, goal)
    yield {"type": "plan.created", "tasks": [t.to_dict() for t in plan.tasks], "planned_by_model": by_model}

    board = Blackboard(goal)
    tasks = plan.by_id()
    queue: asyncio.Queue[Event] = asyncio.Queue()
    running: dict[str, asyncio.Task] = {}

    async def worker(task: Task) -> None:
        try:
            output = await run_task(llm, board, task)
            task.output, task.status = output, TaskStatus.DONE
            await board.post(task.id, task.role.value, task.title, output)
            await queue.put({"type": "task.completed", "id": task.id, "output": output})
        except Exception as exc:  # noqa: BLE001 - surface the failure to the dashboard
            task.status = TaskStatus.FAILED
            await queue.put({"type": "task.failed", "id": task.id, "error": str(exc)[:300]})

    def start_ready() -> list[Event]:
        events = []
        for t in tasks.values():
            if t.status is TaskStatus.PENDING and all(tasks[d].status is TaskStatus.DONE for d in t.depends_on):
                t.status = TaskStatus.RUNNING
                running[t.id] = asyncio.create_task(worker(t))
                events.append({"type": "task.started", "id": t.id, "role": t.role.value, "parallel": 0})
        for e in events:
            e["parallel"] = len(events)
        return events

    for e in start_ready():
        yield e
    while running:
        event = await queue.get()
        running.pop(event["id"], None)
        yield event
        if event["type"] == "task.failed":
            # Anything downstream of a failed task can never run: mark it and stop waiting on it.
            blocked = _downstream(tasks, event["id"])
            for tid in blocked:
                tasks[tid].status = TaskStatus.FAILED
                yield {"type": "task.failed", "id": tid, "error": f"skipped: depends on failed task {event['id']}"}
        for e in start_ready():
            yield e

    report = next((t.output for t in reversed(plan.tasks) if t.role is Role.WRITER and t.status is TaskStatus.DONE), "")
    yield {
        "type": "run.completed",
        "report": report,
        "ok": all(t.status is TaskStatus.DONE for t in tasks.values()),
        "seconds": round(time.time() - started, 1),
        "board_entries": len(await board.snapshot()),
    }


def _downstream(tasks: dict[str, Task], failed: str) -> list[str]:
    out, frontier = [], {failed}
    while frontier:
        nxt = {t.id for t in tasks.values() if set(t.depends_on) & frontier and t.status is TaskStatus.PENDING and t.id not in out}
        out.extend(sorted(nxt))
        frontier = nxt
    return out
