import json

from fastapi.testclient import TestClient

import api.index as api_module


def client(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    api_module._recent.clear()
    return TestClient(api_module.app)


def test_health_reports_demo_engine(monkeypatch):
    body = client(monkeypatch).get("/api/health").json()
    assert body["status"] == "ok"
    assert body["live"] is False


def test_run_streams_events_to_completion(monkeypatch):
    monkeypatch.setattr("omniagent.llm.DemoLLM.__init__", lambda self, delay=0.0: setattr(self, "delay", 0.0))
    res = client(monkeypatch).post("/api/runs", json={"goal": "Plan a small team offsite"})
    events = [json.loads(line) for line in res.text.splitlines() if line]
    types = [e["type"] for e in events]
    assert types[0] == "run.started" and types[-1] == "run.completed"
    assert events[-1]["ok"] is True


def test_rejects_short_goal(monkeypatch):
    assert client(monkeypatch).post("/api/runs", json={"goal": "hi"}).status_code == 422


def test_rate_limit(monkeypatch):
    monkeypatch.setattr(api_module, "RUNS_PER_WINDOW", 1)
    monkeypatch.setattr("omniagent.llm.DemoLLM.__init__", lambda self, delay=0.0: setattr(self, "delay", 0.0))
    c = client(monkeypatch)
    assert c.post("/api/runs", json={"goal": "Plan a small team offsite"}).status_code == 200
    assert c.post("/api/runs", json={"goal": "Plan a small team offsite"}).status_code == 429
