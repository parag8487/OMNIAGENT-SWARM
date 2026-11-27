# OmniAgent Swarm

Give it one goal and a team of AI agents works on it in parallel. A planner breaks the goal
into a dependency graph of tasks, every task whose inputs are ready runs at the same time,
agents share their work on a common board, and a writer turns it all into one plan. The
dashboard streams each step live.

**Live demo:** https://omniagent-swarm.vercel.app

![Dashboard](docs/dashboard.png)

## How it works

```
goal ─▶ planner ─▶ task graph (DAG, up to 7 tasks)
                      │
                      ▼
          scheduler: start every task whose dependencies are done
              │            │            │
          researcher    analyst      critic   … run concurrently (asyncio)
              └──── post results to the shared board ────┘
                      │
                      ▼
                writer ─▶ final plan        (events stream to the UI as NDJSON)
```

- **Planner.** The model returns a JSON plan: tasks with a role, instructions and
  dependencies. The plan is validated (unique ids, known dependencies, no cycles, a final
  writer task). If the model's plan is invalid, a sensible default plan is used instead.
- **Scheduler.** An event loop starts each task the moment its dependencies finish, so
  independent work overlaps. If a task fails, only the tasks downstream of it are skipped.
- **Shared board.** Each agent reads the board before it starts: its dependencies' output in
  full, everything else summarised, within a context budget.
- **Agents.** Four roles: researcher, analyst, critic and writer, each with its own brief.
- **Streaming.** `POST /api/runs` streams `run.started`, `plan.created`, `task.started`,
  `task.completed`, `task.failed` and `run.completed` events as newline-delimited JSON.
- **Resilience.** Gemini calls retry on 429/5xx, honour the server's suggested retry delay,
  and fall back to a second model with its own quota.

Without an API key the swarm runs in **demo mode**: the orchestration is real, and agent
output is clearly labelled placeholder text.

## Run it locally

```bash
# API
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt -r requirements-dev.txt
export GEMINI_API_KEY=...        # optional
uvicorn api.index:app --reload --port 8000

# Dashboard (second terminal)
cd frontend && npm install && npm run dev   # http://localhost:5180
```

Or as one container:

```bash
docker build -t omniagent-swarm .
docker run -p 8000:8000 -e GEMINI_API_KEY=... omniagent-swarm   # http://localhost:8000
```

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `GEMINI_API_KEY` | (unset: demo mode) | Google Gemini API key |
| `OMNIAGENT_MODEL` | `gemini-2.5-flash` | Main model |
| `OMNIAGENT_FALLBACK_MODEL` | `gemini-flash-lite-latest` | Used when the main model is rate-limited |
| `OMNIAGENT_RUNS_PER_10_MIN` | `6` | Runs allowed per client per 10 minutes |

## API

```http
GET  /api/health          → {"status":"ok","engine":"...","live":true,...}
POST /api/runs            {"goal": "Plan the launch of a student hackathon"}
                          → application/x-ndjson event stream
```

## Tests

```bash
pytest -q
```

Covers plan validation (duplicates, unknown dependencies, cycles), parallel scheduling,
failure isolation, the streaming API and the rate limit. CI runs the tests, builds the
dashboard and builds the Docker image.

## Project layout

```
omniagent/        orchestration core (models, planner + scheduler, shared board, LLM clients)
api/index.py      FastAPI app: Vercel serverless entry point and local server
frontend/         Vue 3 + Vite dashboard
tests/            pytest suite
```

## License

MIT
