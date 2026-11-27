"""HTTP API. Runs on Vercel (this file is the serverless entry point) and locally with uvicorn.

POST /api/runs  {"goal": "..."}  -> NDJSON stream of orchestration events
GET  /api/health                  -> engine status
"""

from __future__ import annotations

import json
import os
import sys
import time
from collections import defaultdict, deque
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from omniagent import __version__  # noqa: E402
from omniagent.llm import make_llm  # noqa: E402
from omniagent.models import ROLE_BRIEFS  # noqa: E402
from omniagent.orchestrator import run  # noqa: E402

app = FastAPI(title="OmniAgent Swarm", version=__version__)


class RunRequest(BaseModel):
    goal: str = Field(min_length=8, max_length=500)


@app.get("/api/health")
async def health() -> dict:
    llm = make_llm()
    return {
        "status": "ok",
        "version": __version__,
        "engine": llm.name,
        "live": llm.live,
        "agents": {r.value: b for r, b in ROLE_BRIEFS.items()},
    }


# Light per-client limit so a public demo can't burn through the model quota.
# Per instance only (serverless instances don't share memory); enough to stop casual abuse.
RUNS_PER_WINDOW = int(os.environ.get("OMNIAGENT_RUNS_PER_10_MIN", "6"))
_recent: dict[str, deque[float]] = defaultdict(deque)


def _check_rate(client: str) -> None:
    now = time.monotonic()
    hits = _recent[client]
    while hits and now - hits[0] > 600:
        hits.popleft()
    if len(hits) >= RUNS_PER_WINDOW:
        raise HTTPException(429, "Too many runs from this address. Try again in a few minutes.")
    hits.append(now)


@app.post("/api/runs")
async def create_run(req: RunRequest, request: Request) -> StreamingResponse:
    goal = " ".join(req.goal.split())
    if not goal:
        raise HTTPException(422, "goal is empty")
    forwarded = request.headers.get("x-forwarded-for", "")
    _check_rate(forwarded.split(",")[0].strip() or (request.client.host if request.client else "unknown"))

    async def stream():
        async for event in run(make_llm(), goal):
            yield json.dumps(event) + "\n"

    return StreamingResponse(
        stream(),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


# Serve the built dashboard when running as a single container (Vercel serves it from its CDN).
_dist = Path(__file__).resolve().parent.parent / "frontend" / "dist"
if _dist.is_dir() and not os.environ.get("VERCEL"):
    app.mount("/assets", StaticFiles(directory=_dist / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    async def spa(path: str) -> FileResponse:
        return FileResponse(_dist / "index.html")
