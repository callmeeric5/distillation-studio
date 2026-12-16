# Distillation Studio

Distillation Studio is a portfolio app with a Vite/React frontend, one shared FastAPI API, and project libraries under `backend/`.

## Structure

- `frontend/`: React UI, project catalog, project pages, and typed API clients.
- `api/`: FastAPI entrypoint and thin project adapters.
- `backend/`: project implementation libraries and binaries used by the API.
- `docker-compose.yml`: production Compose file for the Oracle server.
- `docker-compose.local.yml`: local Compose file for smoke testing containers.

## Adding A Backend Project

1. Add the project implementation under `backend/<project_name>`.
2. Keep project logic in `backend/`; API code should only validate, call the project, and serialize responses.
3. Add focused tests beside the project when the implementation has reusable logic.
4. If the project needs compiled artifacts, build them in the API Dockerfile builder stage and copy only runtime artifacts into the final image.

## Adding An API Router

1. Create `api/projects/<project_name>/router.py`, `schemas.py`, and `service.py`.
2. Register the router once in `api/projects/registry.py`.
3. Use stable prefixes under `/api/projects/<project-slug>`.
4. Keep public response shapes explicit in schemas or typed service helpers.

## Adding A Frontend Project Page

1. Add metadata in `frontend/src/data/projects.ts`.
2. Add a typed API client in `frontend/src/api/` if the page talks to FastAPI.
3. Add a project studio component when the project is runnable or interactive.
4. Route slugs are read from project metadata and must keep existing public URLs stable.

## Deployment

Production uses three application containers plus a private database:

- `api`: FastAPI on the internal Compose network, port `8000`.
- `frontend`: Nginx serving the Vite build and proxying `/api/` to `api:8000`.
- `qwen3-0.6b` runs `Qwen/Qwen3-0.6B` for Call_Me_Maybe, RAG, Order Recovery Agent and Transcendence on internal port `8001`. The service retains the `call-me-maybe-model` network alias and existing Hugging Face cache volume.
- `postgres`: private PostgreSQL service with a `traceops` database for website project data.

The Oracle server deploy directory is `/home/ubuntu/distillation-studio`. Cloudflare Origin Certificate files should be placed at:

- `/home/ubuntu/distillation-studio/certs/origin.pem`
- `/home/ubuntu/distillation-studio/certs/origin.key`

The production host reserves public port `443` for its SNI router. The frontend
publishes HTTPS only on `127.0.0.1:8446`; the router must send
`distillation.studio` and `www.distillation.studio` to that upstream. Port `80`
remains published for the HTTP-to-HTTPS redirect.

### Release workflow

GitHub Actions runs tests and builds changed ARM64 images in parallel. On
`main` the CI workflow calls the reusable CD workflow only after all selected
checks and image builds succeed for the same commit. Production tracks commit
tags in the server's `.env`. The workflow promotes the `latest` tags after
the health check. API and model builds use native ARM64 runners. The Vite
build runs on the host architecture and copies static files into ARM64 Nginx.

- The planner compares `main` against its last successful push workflow, so
  failed and superseded releases are included in the next diff. Pull requests
  use their base commit. Weekly regression checks never deploy.
- Changes to a single backend or API adapter select the matching tests plus
  the API import check. Shared API code, dependencies and unknown backend
  projects select all backend suites. Workflow changes run all checks.
  Add new project tests in `.github/workflows/ci.yml` and update
  `.github/scripts/plan.py` when adding a project or a shared dependency.
- Ordinary releases pull and start only the changed services with
  `docker compose up -d --no-deps`. An API-only update reloads the Nginx
  configuration to resolve the upstream again. Production Compose and
  infrastructure changes reconcile the full stack.
- Run `python3 -m unittest discover -s .github/scripts` to test selection
  and deployment commands with a fake Docker client.

The model container stores Hugging Face weights in the `call-me-maybe-hf-cache`
Docker volume. RAG and Order Recovery use the same service.

`TRACEOPS_POSTGRES_PASSWORD` can be added to the deployment `.env` later if you want to replace the Compose default password. Provider API keys for Trace-Ops-Agent are never stored; they are used only for the current request.

### Order Recovery Agent

Open `/projects/fun/order_recovery_agent` for the interactive simulation. The shared
FastAPI router at `/api/projects/order-recovery-agent` uses the Python library
imported from `callmeeric5/order-recory-agent` at `d9390b7`. The standalone
loopback server and evaluation tools are retained for offline work. The website
does not mount that server or its demo credentials.

The fixed workflow needs no credentials. Hosted Qwen uses the existing
`CALL_ME_MAYBE_MODEL_URL` service and its constrained selection endpoint.
DeepSeek uses the visitor's key for each request and sends only observed
simulation data and the action menu. It may incur provider charges. Keep
goals fictional. A page refresh requires re-entering the key.

The website opens a split order with simulated checkout permissions. Use **New
case** to try 13 customer requests across the logistics scenarios. Editing the
request or scenario clears the saved permissions. The customer can then confirm
allowed methods, a deadline in Paris time and a preferred method. The server
checks authorization, zero customer fees, merchant budget and a strict cutoff
before prioritizing the preferred option. Qwen chooses among eligible actions
when there is a choice. The timeline records any preference correction.

Automatic mode binds authorization to the exact proposal and checks it again
at commit. A later cutoff requires customer confirmation. Select **Require
operator approval before booking** to simulate lost capacity and review a new
proposal. Tracking is read-only. Missing deliveries, damage, cancellation,
returns and address changes end with a simulated referral. The demo creates
no support ticket, refund or shipment.

For a commerce pilot, start with read-only recommendations on historical
orders. The demo has a fixed simulation week and handles one affected unit.
Live writes would require authenticated order ownership and consent, durable
case storage, live inventory and carrier quotes, idempotent fulfillment APIs,
reconciliation of delayed events, notifications and a staffed escalation queue.

The browser stores a random bearer token and recent case IDs and statuses in
session storage. Each session has a temporary SQLite database, up to 50 cases
and a one-hour idle limit. The current single API worker manages up to 512
sessions. Restarting it discards the session registry. Reads and mutations
require the session token. At most one Qwen operation and four DeepSeek
operations run concurrently for this project.

Run the simulation tests and gateway tests from the repository root with
the API dependencies and pytest installed.

```sh
PYTHONPATH=. pytest -c backend/order_recovery_agent/pyproject.toml backend/order_recovery_agent/tests
PYTHONPATH=. pytest api/projects/order_recovery_agent
(cd backend/order_recovery_agent && node --test tests/*.test.cjs)
```

### Transcendence

Open `/projects/42projects/transcendence` and choose a fictional mailbox. The
demo scans synthetic headers, groups domains, estimates risk, and tracks
simulated erasure requests. No Google account, OAuth credentials or mail
service are used. Deletion links open real external sites. Letters are
generated in French. The shared Qwen service uses prefix-constrained
decoding to compose the request from approved first-person phrases. The
backend validates the result and supplies the legal text. A labelled template is used when generation fails validation
or the model is unavailable. Draft text stays in the current page.

The API uses `TRANSCENDENCE_DATABASE_URL` on the existing PostgreSQL server.
It creates the dedicated database on existing volumes and initialises its
tables. A project-scoped HttpOnly cookie identifies each demo. Replacing or
resetting the inbox deletes its records. Sessions expire after 24 hours and
a sweep removes expired records every minute.

The backend and Orbit layout are adapted from the 42 team project
[Transcendence](https://github.com/imyassmine/transcendence) at `9053da3`.
See [the team licence](backend/ft_transcendence/LICENSE) and
[the JustDeleteMe licence](backend/ft_transcendence/links/JDM_LICENSE) for the
bundled subset of deletion links covering the demo domains. The standalone
checkout under `backend/transcendence` is optional and excluded from builds.

Run `PYTHONPATH=. pytest backend/ft_transcendence/tests api/projects/transcendence`.
For database tests set `TRANSCENDENCE_TEST_URL` to an isolated asyncpg
SQLAlchemy URL ending in a database name with the suffix `_test`. The tests
drop the project's tables in that database after each case.
