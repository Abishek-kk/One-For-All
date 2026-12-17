# Urban ATC — Backend

Backend API for **Urban ATC — Adaptive Urban Coordination Controller**, which coordinates field
work across four city departments: Water Management, Roads & Traffic, Electricity and Waste
Management. The mobile technician app lives in [`../CityServicesMobile`](../CityServicesMobile).

> **Status: Phase 03.** The API skeleton (configuration, logging, error handling, health checks)
> runs on PostgreSQL 16 with PostGIS 3.4, and the full data model (14 tables) exists as SQLAlchemy
> models, Alembic migrations and Pydantic schemas. Authentication and feature APIs arrive in later
> phases.

## Technology stack

| Area                | Tools                                                         |
| ------------------- | ------------------------------------------------------------- |
| Language            | Python 3.12+                                                  |
| Web framework       | FastAPI, served by Uvicorn                                    |
| Validation & config | Pydantic v2, pydantic-settings, python-dotenv                 |
| Database            | PostgreSQL 16 + PostGIS 3.4 (Docker), SQLAlchemy 2.x (sync), Psycopg 3 |
| Spatial             | GeoAlchemy2 (PostGIS column types), Shapely (GeoJSON conversion) |
| Migrations          | Alembic                                                       |
| Firebase foundation | Firebase Admin SDK (installed, not initialised)               |
| Quality             | Pytest, HTTPX (test client), Ruff (lint and format)           |

## Architecture

Requests flow in one direction; each layer only talks to the one below it.

```
HTTP request
   │
   ▼
api/          Routes: parse the request, call a service, return a schema. No business logic.
   │
   ▼
services/     Business logic and decisions.
   │
   ▼
repositories/ Data access. Services never query the database directly.
   │
   ▼
models/       SQLAlchemy models (database tables). See "Data model" below.

core/         Cross-cutting: settings, logging, exception handling.
db/           Engine, connection pool, sessions, declarative base.
schemas/      Pydantic request and response models.
```

Every error response has the same shape, and internal details are never returned to the client:

```json
{ "error": { "code": "database_unavailable", "message": "The database is temporarily unavailable." } }
```

Logs are human-readable text when `ENVIRONMENT=development` and JSON lines in every other
environment. Database passwords and connection errors' details are never logged.

## Folder structure

```
backend/
├── app/
│   ├── main.py                  App factory: CORS, lifespan, exception handlers, routers
│   ├── api/
│   │   ├── deps.py              Shared dependencies (settings)
│   │   ├── root.py              GET /
│   │   └── v1/
│   │       ├── router.py        Collects all /api/v1 endpoint modules
│   │       └── endpoints/
│   │           └── health.py    GET /api/v1/health and /api/v1/health/ready
│   ├── core/
│   │   ├── config.py            Settings from environment variables and .env
│   │   ├── logging.py           Text / JSON log formatting
│   │   └── exceptions.py        AppError classes and JSON error handlers
│   ├── db/
│   │   ├── base.py              SQLAlchemy declarative base
│   │   └── session.py           Engine, pool, session factory, get_db dependency
│   ├── models/
│   │   ├── enums.py             Status, category and type enumerations
│   │   ├── types.py             UUID keys, UTC timestamps, enum and geometry column helpers
│   │   └── department.py, user.py, asset.py, incident.py, planned_work.py,
│   │       verification.py, action_plan.py, task.py, evidence.py, audit.py, notification.py
│   ├── schemas/
│   │   ├── common.py            Root, health, readiness and error responses
│   │   ├── geo.py               GeoJSON geometry schemas
│   │   └── organization.py, asset.py, incident.py, coordination.py, records.py
│   │                            Create / Update / Response schemas per model
│   ├── services/system_service.py
│   ├── repositories/
│   └── utils/geo.py             GeoJSON <-> PostGIS conversion
├── alembic/
│   ├── env.py                   Reads DATABASE_URL from settings
│   └── versions/                0001 enable PostGIS, 0002 schema, 0003 seed departments/roles
├── tests/
│   ├── test_health.py           No database needed
│   ├── test_database.py         No database needed
│   ├── test_models.py           No database needed: model structure
│   ├── test_schemas.py          No database needed: validation and serialization
│   ├── test_migrations.py       No database needed: migrations rendered offline vs models
│   └── integration/             Needs PostgreSQL + PostGIS (reported NOT EXECUTED without it)
├── docker-compose.yml           PostgreSQL 16 + PostGIS 3.4
├── .env.example
├── alembic.ini
├── pyproject.toml               Project metadata, Ruff and Pytest configuration
└── requirements.txt
```

## Why PostgreSQL and PostGIS

**PostgreSQL** is the system of record for Urban ATC. Incidents, planned work, tasks, verification
requests and action plans are shared by four departments and the control room, change often, and
must stay consistent. Approving a plan and assigning its tasks, for example, has to succeed or
fail as one transaction. PostgreSQL gives Urban ATC those transactions, constraints that protect
data integrity, and mature tooling for backups and migrations.

**PostGIS** adds geography to the database. Almost every Urban ATC question is spatial: which
water mains, cables and roads lie within 50 m of an incident; which planned works overlap in
space and time; which departments' assets sit inside a closure zone. PostGIS stores points,
lines and polygons with proper coordinate systems, measures real distances on the Earth's
surface, and answers these questions with spatial indexes inside the database, instead of
loading every asset into Python.

## Setup

All commands run from the `backend/` directory.

### 1. Python environment

Windows (PowerShell):

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

If PowerShell blocks the activation script, run
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, or use `.venv\Scripts\activate.bat`
from Command Prompt.

Linux / macOS:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Install Docker Desktop

The database runs in Docker, so you do not need to install PostgreSQL or PostGIS yourself.

- **Windows:** download Docker Desktop from https://www.docker.com/products/docker-desktop/ and
  install it with the WSL 2 backend (the default). Restart when asked, then start Docker Desktop
  and wait until it shows "Engine running". Or install it from PowerShell:
  `winget install -e --id Docker.DockerDesktop`
- **macOS:** download Docker Desktop for your chip (Apple silicon or Intel) from the same page,
  or run `brew install --cask docker`, then open Docker from Applications.
- **Linux:** install Docker Engine and the Compose plugin for your distribution:
  https://docs.docker.com/engine/install/

Check it works:

```bash
docker --version
docker compose version
```

### 3. Configure environment variables

Windows (PowerShell):

```powershell
Copy-Item .env.example .env
```

Linux / macOS:

```bash
cp .env.example .env
```

Then edit `.env`:

1. Set `DATABASE_PASSWORD` to a password of your choice.
2. Put the **same** password in `DATABASE_URL`. Docker Compose uses the `DATABASE_*` values to
   create the database; the API and Alembic connect with `DATABASE_URL`. If they differ, the
   API cannot log in.

Never commit `.env`; it is listed in `.gitignore`. Without `DATABASE_URL` the API still starts,
and the readiness check reports the database as `not_configured`.

| Variable                   | Default                 | Notes                                                       |
| -------------------------- | ----------------------- | ----------------------------------------------------------- |
| `APP_NAME`                 | `Urban ATC API`         |                                                             |
| `APP_VERSION`              | `1.0.0`                 |                                                             |
| `ENVIRONMENT`              | `development`           | `development`, `test`, `staging` or `production`            |
| `DEBUG`                    | `false`                 | Must be `false` in staging and production                   |
| `API_V1_PREFIX`            | `/api/v1`               |                                                             |
| `SECRET_KEY`               | development placeholder | **Required** in staging and production                      |
| `BACKEND_HOST` / `_PORT`   | `127.0.0.1` / `8000`    | For your own launch scripts; Uvicorn uses `--host`/`--port` |
| `CORS_ORIGINS`             | empty (CORS off)        | Comma-separated origins; `*` is rejected when deployed      |
| `DATABASE_NAME`            | `urban_atc`             | Docker Compose only                                         |
| `DATABASE_USER`            | `urban_atc_user`        | Docker Compose only                                         |
| `DATABASE_PASSWORD`        | none (required)         | Docker Compose only; `docker compose up` fails without it   |
| `DATABASE_HOST`            | `localhost`             | Reference only; the API reads the host from `DATABASE_URL`  |
| `DATABASE_PORT`            | `5432`                  | Host port Docker publishes PostgreSQL on                    |
| `DATABASE_URL`             | empty                   | `postgresql+psycopg://user:password@host:port/dbname`       |
| `DATABASE_POOL_SIZE`       | `5`                     | Connections kept open in the pool                           |
| `DATABASE_MAX_OVERFLOW`    | `10`                    | Extra connections allowed under load                        |
| `DATABASE_POOL_TIMEOUT`    | `30`                    | Seconds to wait for a free pooled connection                |
| `DATABASE_POOL_RECYCLE`    | `1800`                  | Seconds before a connection is replaced                     |
| `DATABASE_CONNECT_TIMEOUT` | `5`                     | Seconds to wait when opening a connection                   |
| `FIREBASE_PROJECT_ID`      | empty                   | Not used until the Firebase phase                           |
| `LOG_LEVEL`                | `INFO`                  | `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`             |

`DATABASE_URL` must use the `postgresql+psycopg://` driver (a plain `postgresql://` URL is
converted automatically). In staging and production the app refuses to start with the example
password `change_this_password`.

## Database (PostgreSQL 16 + PostGIS 3.4)

The same commands work in Windows PowerShell, macOS and Linux.

### Start the database

```bash
docker compose up -d
```

The first start downloads the `postgis/postgis:16-3.4` image (about 600 MB). The container
restarts automatically with Docker unless you stop it.

> **Port 5432 already in use?** Another PostgreSQL (for example a local Windows install) is
> running. Stop it, or set `DATABASE_PORT=5433` in `.env` and use port 5433 in `DATABASE_URL`.

### Check status and logs

```bash
docker compose ps            # STATUS should read "healthy"
docker compose logs -f db    # follow the database log; Ctrl+C to stop following
```

### Stop the database

```bash
docker compose down
```

Your data is kept in the `urban_atc_pgdata` Docker volume and is still there after the next
`docker compose up -d`.

> **Warning:** `docker compose down -v` also deletes that volume and **all database data**. Do not
> use it unless you mean to start from an empty database.

### Run migrations

With the database running and `.env` configured:

```bash
alembic upgrade head     # apply all migrations
alembic current          # show the applied revision
alembic history          # list all migrations
```

| Revision        | What it does                                                         |
| --------------- | -------------------------------------------------------------------- |
| `20261217_0001` | Enables the PostGIS extension                                        |
| `20261217_0002` | Creates the 14 tables, their constraints and indexes (see below)     |
| `20261217_0003` | Seeds the four departments and three roles (reference data)          |

Check the tables after migrating:

```bash
docker compose exec db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "\dt"'
```

When models change, generate a migration and **review it before applying**; autogenerate does
not create sequences, triggers or data:

```bash
alembic revision --autogenerate -m "describe the change"
```

### Verify PostGIS

From the command line:

```bash
docker compose exec db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT PostGIS_Version();"'
docker compose exec db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT PostGIS_Full_Version();"'
```

Or open an interactive SQL shell and run the queries yourself:

```bash
docker compose exec db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
```

```sql
SELECT PostGIS_Version();          -- e.g. 3.4 USE_GEOS=1 USE_PROJ=1 USE_STATS=1
SELECT PostGIS_Full_Version();
\q
```

### Check readiness through FastAPI

`GET /api/v1/health` is a **liveness** check: it answers as long as the API process runs.
`GET /api/v1/health/ready` is a **readiness** check: it opens a real database connection and runs
`SELECT 1`.

Windows (PowerShell):

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health/ready
```

Linux / macOS:

```bash
curl -i http://127.0.0.1:8000/api/v1/health/ready
```

| Situation                    | HTTP | Body                                                            |
| ---------------------------- | ---- | --------------------------------------------------------------- |
| Database reachable           | 200  | `{"status": "ready", "checks": {"database": "ok"}}`             |
| Database down or wrong login | 503  | `{"status": "not_ready", "checks": {"database": "unavailable"}}`  |
| `DATABASE_URL` not set       | 503  | `{"status": "not_ready", "checks": {"database": "not_configured"}}` |

(`Invoke-RestMethod` treats a 503 as an error and prints the body in red; that is expected.)

### Using the database in an endpoint (from Phase 03)

```python
from app.db import DbSession


@router.get("/example")
def example(session: DbSession) -> dict[str, int]:
    # One session per request; closed (and rolled back if not committed) afterwards.
    return {"value": session.execute(text("SELECT 1")).scalar_one()}
```

If the database is unreachable during a request, the API answers `503 database_unavailable`
without exposing connection details.

## Data model

### Conventions

- **Keys:** UUID primary keys (`gen_random_uuid()`), except `audit_logs` (sequential BIGINT, so
  entries sort in the order they were written).
- **Time:** every timestamp is `timestamptz`; the API's database sessions use the UTC timezone.
- **Geography:** PostGIS geometry in **EPSG:4326** (longitude/latitude, as phone GPS and GeoJSON
  use). Measure metres by casting to geography: `ST_DWithin(a::geography, b::geography, 100)`.
  `location` columns are Points; `geometry` columns accept Point, LineString, Polygon and their
  Multi* forms. Every geometry column has a GiST index.
- **API geometry:** GeoJSON, positions as `[longitude, latitude]` (`app/schemas/geo.py`).
- **Enumerations:** stored as `VARCHAR` with a `CHECK` constraint (not native enum types), so new
  values only need a constraint change in a migration.
- **Reference numbers:** `INC-000001`, `PW-000001`, `AP-000001` come from database sequences, so
  concurrent submissions never collide.
- **Deletes:** every foreign key is `ON DELETE RESTRICT`. Records are closed, cancelled or
  deactivated (`is_active`), never deleted, so history stays attributable.
- **Nothing is trusted by default:** incidents start `REPORTED`, verifications `PENDING`, asset
  records `UNVERIFIED` with reliability `UNKNOWN`, and action plans `PENDING_APPROVAL`. The
  database refuses an approved plan without `approved_by`/`approved_at`, and a verification
  decision without a verifier.
- **Audit log:** append-only. A trigger rejects `UPDATE`, `DELETE` and `TRUNCATE` on `audit_logs`.

### Tables

| Table                    | Holds                                                              |
| ------------------------ | ------------------------------------------------------------------ |
| `departments`            | The four departments (seeded)                                      |
| `roles`                  | FIELD_WORKER, DEPARTMENT_ADMIN, CENTRAL_ADMIN (seeded)             |
| `users`                  | Staff: employee ID, contact details, department, role. No passwords |
| `infrastructure_assets`  | Mapped assets with geometry, source, reliability, verification     |
| `incidents`              | Unexpected problems: severity, priority, status, GPS point, area   |
| `planned_works`          | Planned maintenance with a time window and coordination needs      |
| `verifications`          | Requests to confirm a record on site, and their outcome            |
| `action_plans`           | Coordinated responses to one incident or one planned work          |
| `approvals`              | Human reviews of action plans                                      |
| `tasks`                  | Work assigned to one field worker                                  |
| `task_progress_updates`  | A task's timeline: progress, obstacles, requests for help          |
| `evidence`               | Photo/file references and metadata (files live in object storage)  |
| `audit_logs`             | Append-only history of operational changes                         |
| `notifications`          | Messages to users, optionally linked to a record                   |

### Relationships

```
departments 1─* users, infrastructure_assets, incidents, planned_works, tasks, verifications
roles       1─* users
users       1─* incidents (reported_by), planned_works (submitted_by), tasks (assigned_to),
                notifications (recipient_id), evidence (uploaded_by), audit_logs (actor_id),
                approvals (reviewed_by), task_progress_updates (author_id)
incidents     1─* action_plans, evidence
planned_works 1─* action_plans, evidence
action_plans  1─* tasks, approvals          (each plan: exactly one incident OR planned work)
tasks         1─* task_progress_updates, evidence
verifications 1─* evidence                  (each evidence row: exactly one parent record)
verifications ─> any record via (reference_type, reference_id)   (checked by services)
```

## Run the server

```bash
uvicorn app.main:app --reload --reload-dir app
```

`--reload-dir app` restarts the server only when application code changes. Without it, Uvicorn
also watches `.venv` and can stall while `pip install` changes files there.

To reach the API from a phone on the same Wi-Fi (for the mobile app):

```bash
uvicorn app.main:app --reload --reload-dir app --host 0.0.0.0 --port 8000
```

| URL                                       | What                  |
| ----------------------------------------- | --------------------- |
| http://127.0.0.1:8000                     | API information       |
| http://127.0.0.1:8000/api/v1/health       | Liveness check        |
| http://127.0.0.1:8000/api/v1/health/ready | Database readiness    |
| http://127.0.0.1:8000/docs                | Swagger UI            |
| http://127.0.0.1:8000/redoc               | ReDoc                 |

## Tests and code quality

```bash
pytest -v
ruff check .
ruff format --check .
```

Tests in `tests/integration/` need PostgreSQL + PostGIS. They connect to the server in
`DATABASE_URL` (or `TEST_DATABASE_URL`, if set), create a throwaway database named
`<database>_pytest`, run the real migrations into it, and drop it afterwards; your development
data is never touched. The database user needs the `CREATEDB` privilege (the Docker Compose user
has it).

Without a reachable server they are skipped and listed as **NOT EXECUTED** in the summary, so
`pytest` still runs on machines without Docker. To run only them, and fail instead of skipping:

```bash
docker compose up -d
pytest -v -m integration --require-db
```

Use `ruff format .` and `ruff check . --fix` to fix formatting and auto-fixable lint issues.
