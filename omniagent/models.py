"""Data model shared by the planner, the agents and the API."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class Role(str, Enum):
    """The specialist agents a plan can assign work to."""

    RESEARCHER = "researcher"
    ANALYST = "analyst"
    CRITIC = "critic"
    WRITER = "writer"


ROLE_BRIEFS: dict[Role, str] = {
    Role.RESEARCHER: "Gathers the facts, context and prior art the goal depends on.",
    Role.ANALYST: "Breaks the problem down, compares options and quantifies trade-offs.",
    Role.CRITIC: "Stress-tests the other agents' work: risks, gaps and weak assumptions.",
    Role.WRITER: "Turns the team's findings into one clear, actionable deliverable.",
}


class TaskStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


@dataclass
class Task:
    id: str
    role: Role
    title: str
    instructions: str
    depends_on: list[str] = field(default_factory=list)
    status: TaskStatus = TaskStatus.PENDING
    output: str = ""

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "role": self.role.value,
            "title": self.title,
            "instructions": self.instructions,
            "depends_on": list(self.depends_on),
            "status": self.status.value,
        }


@dataclass
class Plan:
    goal: str
    tasks: list[Task]

    def by_id(self) -> dict[str, Task]:
        return {t.id: t for t in self.tasks}

    def validate(self) -> None:
        """Reject plans the scheduler could not finish: unknown dependencies or cycles."""
        ids = {t.id for t in self.tasks}
        if len(ids) != len(self.tasks):
            raise ValueError("duplicate task ids in plan")
        for t in self.tasks:
            missing = set(t.depends_on) - ids
            if missing:
                raise ValueError(f"task {t.id} depends on unknown tasks {sorted(missing)}")
        # Kahn's algorithm: every task must become schedulable.
        remaining = {t.id: set(t.depends_on) for t in self.tasks}
        while remaining:
            ready = [tid for tid, deps in remaining.items() if not deps]
            if not ready:
                raise ValueError("plan has a dependency cycle")
            for tid in ready:
                del remaining[tid]
            for deps in remaining.values():
                deps.difference_update(ready)
