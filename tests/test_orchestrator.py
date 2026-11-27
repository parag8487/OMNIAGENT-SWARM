import asyncio
import json

import pytest

from omniagent.blackboard import Blackboard
from omniagent.llm import DemoLLM
from omniagent.models import Plan, Role, Task
from omniagent.orchestrator import default_plan, make_plan, run


def collect(llm, goal):
    async def go():
        return [e async for e in run(llm, goal)]

    return asyncio.run(go())


class ScriptedLLM:
    """Records the order of calls and how many ran at the same time."""

    name, live = "scripted", True

    def __init__(self, plan_json=None, fail_role=None):
        self.plan_json = plan_json
        self.fail_role = fail_role
        self.active = 0
        self.max_parallel = 0
        self.prompts: dict[str, str] = {}

    async def complete(self, system, prompt, *, json_mode=False):
        if json_mode:
            return json.dumps(self.plan_json) if self.plan_json else "not json"
        role = system.split("\n")[0].removeprefix("ROLE: ")
        self.active += 1
        self.max_parallel = max(self.max_parallel, self.active)
        await asyncio.sleep(0.05)
        self.active -= 1
        if role == self.fail_role:
            raise RuntimeError("boom")
        self.prompts[role] = prompt
        return f"{role} output"


def test_default_plan_is_valid_and_ends_with_writer():
    plan = default_plan("ship a feature")
    plan.validate()
    assert plan.tasks[-1].role is Role.WRITER


def test_cycle_is_rejected():
    plan = Plan("g", [Task("a", Role.ANALYST, "a", "", ["b"]), Task("b", Role.WRITER, "b", "", ["a"])])
    with pytest.raises(ValueError, match="cycle"):
        plan.validate()


def test_bad_model_plan_falls_back_to_default():
    plan, by_model = asyncio.run(make_plan(ScriptedLLM(plan_json=None), "goal text here"))
    assert not by_model
    assert [t.id for t in plan.tasks] == [t.id for t in default_plan("x").tasks]


def test_model_plan_without_final_writer_is_rejected():
    bad = {"tasks": [{"id": "a", "role": "analyst", "title": "t", "instructions": "i", "depends_on": []},
                     {"id": "b", "role": "critic", "title": "t", "instructions": "i", "depends_on": ["a"]}]}
    _, by_model = asyncio.run(make_plan(ScriptedLLM(plan_json=bad), "goal text here"))
    assert not by_model


def test_independent_tasks_run_in_parallel_and_dependencies_wait():
    llm = ScriptedLLM()
    events = collect(llm, "plan a product launch")
    assert llm.max_parallel == 2  # research + analysis together
    order = [e["id"] for e in events if e["type"] == "task.completed"]
    assert order.index("review") > max(order.index("research"), order.index("analysis"))
    assert order[-1] == "report"
    assert events[-1]["type"] == "run.completed" and events[-1]["ok"]


def test_agents_see_teammates_work_on_the_shared_board():
    llm = ScriptedLLM()
    collect(llm, "plan a product launch")
    assert "researcher output" in llm.prompts["critic"]
    assert "analyst output" in llm.prompts["critic"]
    assert "critic output" in llm.prompts["writer"]


def test_failure_skips_downstream_tasks_but_finishes_the_run():
    events = collect(ScriptedLLM(fail_role="analyst"), "plan a product launch")
    failed = {e["id"] for e in events if e["type"] == "task.failed"}
    assert failed == {"analysis", "review", "report"}
    assert events[-1]["type"] == "run.completed" and not events[-1]["ok"]


def test_demo_engine_runs_end_to_end():
    events = collect(DemoLLM(delay=0), "launch a student hackathon")
    assert events[0]["live"] is False
    assert events[-1]["ok"] and "launch a student hackathon" in events[-1]["report"]


def test_board_context_puts_dependencies_first():
    async def go():
        b = Blackboard("g")
        await b.post("x", "analyst", "Other", "other work " * 100)
        await b.post("d", "researcher", "Dep", "dependency work")
        return await b.context_for("t", ["d"])

    ctx = asyncio.run(go())
    assert ctx.index("Dep") < ctx.index("Other")
    assert "summary" in ctx
