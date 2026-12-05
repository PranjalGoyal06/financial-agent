# SCALE Finance Agent

SCALE Finance Agent is a portfolio-aware investment intelligence prototype. This
development workspace contains a React chat UI, a FastAPI backend, and a
streaming chat runtime that can call Groq when credentials are configured.

The current application includes:

- React 19 + Mantine frontend in `frontend/` (TanStack Query, a typed client generated from the backend's OpenAPI schema)
- FastAPI backend in `backend/`; every route lives under `/api/v1`
- Server-sent events chat endpoint at `POST /api/v1/chat`
- Deep research runs streamed at `GET /api/v1/research/stream/{run_id}`
- Portfolio CSV upload endpoint at `POST /api/v1/portfolio/upload`
- Health endpoint at `GET /api/v1/health`
- Local user stub with no authentication
- Docker Compose services for Postgres and Chroma

If `GROQ_API_KEY` and `GROQ_MODEL` are not set, the backend uses an explicit
local response so the chat flow can still be tested.

## Prerequisites

- Python 3.11 or 3.12
- uv
- Node.js and npm
- Docker Desktop or another Docker Compose runtime

## Setup

Run all commands from this `dev/` directory.

```bash
uv sync
cd frontend
npm install
cd ..
```

Create a local `.env` file if you want Groq-backed responses:

```bash
GROQ_API_KEY=your-groq-api-key
GROQ_MODEL=llama-3.1-8b-instant
```

The app will still run without these values by using the local response path.

## Run Locally

Start the supporting services:

```bash
docker compose up -d
```

Start the backend API:

```bash
.venv/bin/uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

Scheduled research runs in a separate worker process (it runs nothing until
you create a schedule). Start it in another terminal if you use schedules:

```bash
cd backend && ../.venv/bin/python -m app.worker
```

For a single-process setup, set `SCHEDULER_IN_WEB=true` in `.env` instead.
One-off runs from the command line (handy for a system cron):

```bash
cd backend && ../.venv/bin/python -m app.cli research [--watchlist ID]
cd backend && ../.venv/bin/python -m app.cli resume RUN_ID
```

In another terminal, start the frontend:

```bash
cd frontend
npm run dev -- --host 127.0.0.1
```

Open `http://127.0.0.1:5173/`.

## Verify

Run backend tests:

```bash
.venv/bin/pytest
```

Check and build the frontend:

```bash
cd frontend
npm run lint
npm run format:check
npm test
npm run build
```

After changing a backend route or schema, regenerate the typed API client and
commit the result (CI fails if it is stale):

```bash
cd frontend
npm run gen:api
```

Score stored research output offline (citation precision, schema validity,
run-to-run agreement). No LLM calls are made:

```bash
cd backend
uv run python -m app.evals.harness
```

Every ticker verdict is also logged with its date and price in the
`recommendation_log` table, for scoring against later prices.

## Useful URLs

- Frontend: `http://127.0.0.1:5173/`
- Backend health: `http://127.0.0.1:8000/api/v1/health`
- API docs: `http://127.0.0.1:8000/docs` (every route lives under `/api/v1`)
- Model catalog: `http://127.0.0.1:8000/api/v1/models`
- Portfolio: `http://127.0.0.1:8000/api/v1/portfolio`
- Chroma: `http://127.0.0.1:8001/`
