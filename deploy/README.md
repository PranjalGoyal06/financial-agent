# Running PAISA on a home server

`compose.homelab.yml` runs the whole app as an always-on Docker stack:

| Service    | What it does                                                             |
| ---------- | ------------------------------------------------------------------------ |
| `postgres` | Primary data store (named volume `postgres_data`)                        |
| `chroma`   | Vector store (named volume `chroma_data`)                                |
| `migrate`  | One-shot `alembic upgrade head`; must succeed before the api starts      |
| `api`      | FastAPI (uvicorn) with `SCHEDULER_IN_WEB=false`                          |
| `worker`   | `python -m app.worker`, the only process that runs scheduled research    |
| `web`      | nginx serving the built frontend and proxying `/api` and `/docs` to `api` |

Only `web` publishes a port (default `8080`). Everything restarts with
`restart: unless-stopped`. The backend image is shared by `migrate`, `api` and
`worker`. Both images build for amd64 and arm64.

The laptop workflow (`docker compose up -d` at the repo root, uvicorn and Vite
run by hand) is unchanged; this stack uses its own project name (`paisa`),
containers and volumes.

## First deploy

Needs Docker with the Compose plugin (v2.24 or newer).

```bash
git clone <repo-url> paisa && cd paisa
cp .env.example deploy/.env
$EDITOR deploy/.env      # set POSTGRES_PASSWORD and your API keys
docker compose -f deploy/compose.homelab.yml up -d --build
docker compose -f deploy/compose.homelab.yml ps
```

Then open `http://<server>:8080/`. `deploy/.env` is git-ignored; never commit it.

`DATABASE_URL`, `CHROMA_HOST`, `CHROMA_PORT` and `SCHEDULER_IN_WEB` in the env
file are ignored here: the stack sets them to point at its own containers. Use
`WEB_PORT` / `WEB_BIND` to change the published port or bind address. For a
local Ollama on the server, set `OLLAMA_BASE_URL=http://host.docker.internal:11434`.

## Update

```bash
git pull
docker compose -f deploy/compose.homelab.yml up -d --build
```

`migrate` runs again before the new api starts. Back up first if the update
includes migrations (`backend/migrations/versions/`).

## Health and logs

```bash
docker compose -f deploy/compose.homelab.yml ps            # health per service
docker compose -f deploy/compose.homelab.yml logs -f api worker
curl http://<server>:8080/api/v1/health                      # database, chroma, LLM checks
```

The api healthcheck calls `/api/v1/health`. The worker touches a heartbeat file
every 30 seconds while its scheduler runs; it turns unhealthy if the file is
more than two minutes old. Research run logs (`logs/runs/*.jsonl`) live in the
`run_logs` volume, shared by api and worker.

## Back up Postgres

Same custom-format dumps as the existing `db-backups/` folder:

```bash
mkdir -p ~/paisa-backups
docker compose -f deploy/compose.homelab.yml exec -T postgres \
  sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' \
  > ~/paisa-backups/paisa_$(date +%Y%m%d_%H%M).dump
```

A nightly cron entry with that command is enough; copy the dumps off the box
(for example to the laptop's `db-backups/`). Chroma holds derived research
embeddings; to keep it too, back up the `paisa_chroma_data` volume with
`docker run --rm -v paisa_chroma_data:/data -v ~/paisa-backups:/out alpine tar czf /out/chroma.tgz -C /data .`

## Restore

```bash
docker compose -f deploy/compose.homelab.yml stop api worker
docker compose -f deploy/compose.homelab.yml exec -T postgres \
  sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --no-owner' \
  < ~/paisa-backups/paisa_YYYYMMDD_HHMM.dump
docker compose -f deploy/compose.homelab.yml up -d
```

A dump from the laptop (database `scale_finance`, user `scale`) restores the
same way; `--no-owner` maps it onto the stack's user. `migrate` brings an older
dump up to the current schema on the next `up`.

## Reach it remotely

Do not expose the stack to the internet: it has no authentication. Use
[Tailscale](https://tailscale.com/) on the server and your devices and open
`http://<server-tailscale-name>:8080/`. To accept connections only over
Tailscale, set `WEB_BIND` in `deploy/.env` to the server's Tailscale IP
(`tailscale ip -4`).

## Pointing the laptop at the homelab database

Optional. Publish Postgres on the Tailscale interface with the override file:

```bash
# in deploy/.env: POSTGRES_BIND=<server tailscale IP>  (POSTGRES_PORT defaults to 5432)
docker compose -f deploy/compose.homelab.yml -f deploy/compose.expose-db.yml up -d
```

Then in the laptop's `.env`:

```bash
DATABASE_URL=postgresql+asyncpg://paisa:<password>@<server-tailscale-name>:5432/paisa
```

Keep `SCHEDULER_IN_WEB=false` on the laptop so scheduled runs happen only on the
server's worker. Chroma stays local to each machine.
