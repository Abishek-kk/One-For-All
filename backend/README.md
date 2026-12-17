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
│   │   ├── deps.py              Shared dependencies (settings, incident list filters)
│   │   ├── root.py              GET /
│   │   └── v1/
│   │       ├── router.py        Collects all /api/v1 endpoint modules
│   │       └── endpoints/
│   │           ├── health.py    GET /api/v1/health and /api/v1/health/ready
│   │           ├── auth.py      GET /api/v1/auth/me and /api/v1/auth/permissions
│   │           ├── users.py     GET /api/v1/users/me
│   │           ├── incidents.py     /api/v1/incidents
│   │           ├── planned_works.py /api/v1/planned-works
│   │           └── gis.py           /api/v1/gis/*
│   ├── gis/
│   │   ├── overpass.py          OpenStreetMap download (Overpass, cached) and GeoJSON conversion
│   │   ├── geojson.py           GeoJSON validation for imports
│   │   ├── importer.py          GeoJSON -> PostGIS with an import report
│   │   ├── queries.py           Nearby / bbox / incident-marker spatial queries
│   │   ├── simulated.py         Labelled synthetic sample data generator
│   │   ├── sources.py           Data source labels, visibility and reliability rules
│   │   └── cli.py               python -m app.gis.cli ...
│   ├── auth/
│   │   ├── firebase.py          Firebase Admin ID token verification (initialised once, lazily)
│   │   ├── service.py           Verified identity -> PostgreSQL user (and first-sign-in linking)
│   │   ├── dependencies.py      Bearer token, CurrentUser, require_permissions, require_roles
│   │   └── schemas.py           Responses of the auth endpoints
│   ├── core/
│   │   ├── config.py            Settings from environment variables and .env
│   │   ├── logging.py           Text / JSON log formatting
│   │   ├── security.py          Permission matrix, scopes, department isolation checks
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
│   ├── services/                system_service.py, incident_service.py,
│   │                            planned_work_service.py, reports.py (shared helpers),
│   │                            urban_state.py, reliability.py, dependency_graph.py,
│   │                            impact_service.py (shared state, graph, potential impacts)
│   │                            multi_incident_service.py (incident list for the agent)
│   ├── repositories/
│   └── utils/geo.py             GeoJSON <-> PostGIS conversion
├── alembic/
│   ├── env.py                   Reads DATABASE_URL from settings
│   └── versions/                0001 enable PostGIS, 0002 schema, 0003 seed departments/roles,
│                                0004 users.firebase_uid, 0005 planned work starts PENDING,
│                                0006 places table + WATER_ASSET category
├── data/
│   ├── osm/chennai-central/     OpenStreetMap layers as GeoJSON (raw/ cache is git-ignored)
│   ├── simulated/               SIMULATED sample infrastructure (GeoJSON)
│   └── dependencies/            Explicit infrastructure dependencies (JSON)
├── tests/
│   ├── test_health.py           No database needed
│   ├── test_database.py         No database needed
│   ├── test_models.py           No database needed: model structure
│   ├── test_schemas.py          No database needed: validation and serialization
│   ├── test_migrations.py       No database needed: migrations rendered offline vs models
│   ├── test_auth.py             No database needed: tokens (Firebase mocked), auth endpoints
│   ├── test_permissions.py      No database needed: permission matrix, isolation, role rules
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
| `FIREBASE_PROJECT_ID`      | empty                   | Firebase project whose ID tokens are accepted               |
| `FIREBASE_CREDENTIALS_PATH`| empty                   | Service account JSON path (outside the repo, never committed)|
| `FIREBASE_CHECK_REVOKED`   | `false`                 | Also reject revoked tokens; needs the service account       |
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

### Using the database in an endpoint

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

## Authentication and access control

Firebase Authentication proves **who** the caller is. PostgreSQL decides **what** they may do.
There is no username/password endpoint and no password is stored in the backend.

```
mobile app ──sign in──> Firebase Auth ──ID token──> mobile app
mobile app ──Authorization: Bearer <ID token>──> FastAPI
FastAPI: verify token (Firebase Admin SDK: signature, expiry, audience = this project)
      -> firebase_uid -> users row (PostgreSQL) -> active? -> role + department -> permissions
```

Role and department are **always** read from the `users` row. A role or department sent by the
client (body, query, header) or carried as a custom claim in the token is ignored.

### 1. Firebase project setup

1. Create a project at https://console.firebase.google.com (or use the existing one).
2. **Authentication > Sign-in method**: enable *Email/Password* (or the provider the app uses).
3. **Authentication > Users**: add each staff member, or let the app create them. Self sign-up
   gives a Firebase identity only, never an Urban ATC account (see 3).
4. **Project settings > General**: copy the *Project ID* into `FIREBASE_PROJECT_ID`.

### 2. Service account (backend only)

Verifying ID tokens needs only `FIREBASE_PROJECT_ID`. A service account is needed for
`FIREBASE_CHECK_REVOKED=true` and for later admin features.

1. **Project settings > Service accounts > Generate new private key** downloads a JSON file.
2. Store it **outside this repository** (or in `backend/secrets/`, which is git-ignored) and set
   `FIREBASE_CREDENTIALS_PATH` to its absolute path.
3. Never commit it, paste it into chat or tickets, or ship it in the mobile app. `.gitignore`
   blocks `*service-account*.json`, `firebase-adminsdk*.json`, `*-credentials.json` and
   `secrets/`.

```dotenv
FIREBASE_PROJECT_ID=urban-atc-12345
FIREBASE_CREDENTIALS_PATH=C:/secure/urban-atc-firebase-adminsdk.json
FIREBASE_CHECK_REVOKED=false
```

The Firebase Admin SDK is initialised once, on the first authenticated request. With no Firebase
settings, or an unreadable credentials file, the API still starts; protected endpoints answer
`503 authentication_not_configured` (fail closed) and the startup log says why.

### 3. Accounts and roles (provisioning)

A sign-in is accepted only for a **provisioned** `users` row: active, with a role (and a
department, except central administrators). Nobody can register or pick their own role.

* A CENTRAL_ADMIN (or a trusted script with database access) creates the row and its role.
  Role changes go through `ensure_can_assign_role`: only CENTRAL_ADMIN may assign roles, and no
  one may change their own role or department.
* Linking: set `users.firebase_uid` to the Firebase UID, or let the first sign-in link it. That
  happens only when the token's email is **verified by Firebase**, equals the row's email, and
  the row has no `firebase_uid` yet; the link is written to `audit_logs`
  (`FIREBASE_IDENTITY_LINKED`). `firebase_uid` and `email` are unique, so one identity can never
  map to two users.
* Deactivate with `users.is_active = false` (or deactivate the department). The next request is
  rejected with `403 account_inactive`; no token revocation is needed.

### 4. Frontend: getting and sending the ID token

```ts
import { getAuth, signInWithEmailAndPassword } from 'firebase/auth';

const auth = getAuth(app);
await signInWithEmailAndPassword(auth, email, password);           // Firebase, not our API
const idToken = await auth.currentUser!.getIdToken();              // refreshed automatically

const res = await fetch(`${API_URL}/api/v1/auth/me`, {
  headers: { Authorization: `Bearer ${idToken}` },
});
```

ID tokens expire after one hour. Call `getIdToken()` before each request (it refreshes when
needed) and, on `401 token_expired`, call `getIdToken(true)` and retry once. The mobile app
currently signs in against its mock API with an employee ID; switching it to Firebase is a
frontend change outside this phase.

### Roles and permissions

| Permission                      | FIELD_WORKER | DEPARTMENT_ADMIN | CENTRAL_ADMIN |
| ------------------------------- | :----------: | :--------------: | :-----------: |
| `profile:read`                  | yes          | yes              | yes           |
| `incident:submit`               | yes          |                  |               |
| `planned_work:submit`           | yes          |                  |               |
| `submission:read_own`           | yes          |                  |               |
| `task:read_assigned`            | yes          |                  |               |
| `task:update_progress`          | yes          |                  |               |
| `evidence:upload`               | yes          |                  |               |
| `department_records:read`       |              | own department   | all           |
| `submission:review`             |              | own department   | all           |
| `report:verify`                 |              | own department   | all           |
| `action_plan:review`            |              | own department   | all           |
| `action_plan:decide`            |              | own department   | all           |
| `task:assign`                   |              | own department   | all           |
| `department_operations:monitor` |              | own department   | all           |
| `city_operations:read`          |              |                  | yes           |
| `cross_department:review`       |              |                  | yes           |
| `department:administer`         |              |                  | yes           |
| `user:manage`                   |              |                  | yes           |
| `city_approval:manage`          |              |                  | yes           |

The matrix lives in `app/core/security.py` (`ROLE_PERMISSIONS`). This phase adds the checks;
the business endpoints that use them come in later phases.

### Department isolation

Every role has a scope, applied on top of its permissions:

| Role             | Scope        | Records it can reach                                         |
| ---------------- | ------------ | ------------------------------------------------------------ |
| CENTRAL_ADMIN    | `CITY`       | All departments                                              |
| DEPARTMENT_ADMIN | `DEPARTMENT` | Records whose `department_id` is the admin's department      |
| FIELD_WORKER     | `OWN`        | Records they reported, submitted, uploaded or are assigned   |

Enforced on the server, never by frontend filtering. Every endpoint that touches records must:

* **Lists**: add `scope_filter(user, department_column=..., owner_columns=[...])` to the query,
  so out-of-scope rows are never loaded.
* **One record by ID**: load it, then call
  `ensure_record_access(user, permission, department_id=..., owner_ids=[...])` before using it.
  A guessed ID from another department gets `403` (prevents IDOR).

```python
from typing import Annotated
from fastapi import Depends
from app.auth import CurrentUser, require_permissions
from app.core.security import AuthenticatedUser, Permission, ensure_record_access, scope_filter


@router.get("/incidents")
def list_incidents(user: CurrentUser, session: DbSession):
    return session.scalars(
        select(Incident).where(
            scope_filter(
                user, department_column=Incident.department_id, owner_columns=[Incident.reported_by]
            )
        )
    )


@router.post("/verifications/{verification_id}/decision")
def decide(
    verification_id: uuid.UUID,
    session: DbSession,
    user: Annotated[AuthenticatedUser, Depends(require_permissions(Permission.REPORT_VERIFY))],
):
    verification = session.get(Verification, verification_id)
    ensure_record_access(user, Permission.REPORT_VERIFY, department_id=verification.department_id)
```

### Authentication endpoints

All need `Authorization: Bearer <Firebase ID token>`.

| Endpoint                      | Returns                                                        |
| ----------------------------- | -------------------------------------------------------------- |
| `GET /api/v1/auth/me`         | `id`, `full_name`, `email`, `role {code, name}`, `department {id, code, name}` or null, `account_status` |
| `GET /api/v1/auth/permissions`| `role`, `scope` (`CITY`/`DEPARTMENT`/`OWN`), `department_id`, `permissions` |
| `GET /api/v1/users/me`        | The profile: `/auth/me` plus `employee_id`, `phone_number`, `created_at`, `updated_at` |

| Status | `error.code`                                   | When                                          |
| ------ | ---------------------------------------------- | --------------------------------------------- |
| 401    | `not_authenticated`                            | No `Authorization: Bearer` header             |
| 401    | `invalid_token`, `token_expired`, `token_revoked`, `account_disabled` | Token fails verification |
| 403    | `account_not_provisioned`                      | Valid Firebase sign-in, no Urban ATC account  |
| 403    | `account_inactive`                             | User or department deactivated                |
| 403    | `forbidden`, `self_role_change`                | Authenticated but not permitted               |
| 503    | `authentication_not_configured`, `authentication_unavailable` | Firebase not set up / keys unreachable |

```bash
curl -H "Authorization: Bearer $ID_TOKEN" http://127.0.0.1:8000/api/v1/auth/me
```

Tokens, service account contents and Firebase error messages are never logged or returned;
rejections are logged by kind only (for example `reason=expired`).

## Incident and planned-work APIs

All endpoints need `Authorization: Bearer <Firebase ID token>`. The reporter or submitter,
status, number (`INC-000123`, `PW-000123`) and timestamps are set by the server; the request
cannot set them (unknown fields are rejected).

| Method and path                            | Who                                      |
| ------------------------------------------ | ---------------------------------------- |
| `POST /api/v1/incidents`                   | FIELD_WORKER                             |
| `GET /api/v1/incidents`                    | Everyone, filtered by scope (below)      |
| `GET /api/v1/incidents/{id}`               | Everyone, if the record is in scope      |
| `PATCH /api/v1/incidents/{id}/status`      | DEPARTMENT_ADMIN (own department), CENTRAL_ADMIN |
| `POST /api/v1/planned-works`               | FIELD_WORKER                             |
| `GET /api/v1/planned-works`                | Everyone, filtered by scope              |
| `GET /api/v1/planned-works/{id}`           | Everyone, if the record is in scope      |
| `PATCH /api/v1/planned-works/{id}/status`  | DEPARTMENT_ADMIN (own department), CENTRAL_ADMIN |

Scope: a field worker sees what they submitted; a department admin sees their department's
records; a central admin sees everything. Out-of-scope IDs get `403`. Nobody can change the
status of a record they submitted (`403 own_submission`).

Lists take `?status=REPORTED&department_id=<uuid>&limit=50&offset=0` and return
`{"items": [...], "total": n, "limit": 50, "offset": 0}`, newest first. The incident list
also filters by lifecycle, department code, severity, reported date and location (see
[Multi-incident management](#multi-incident-management)).

```bash
curl -X POST http://127.0.0.1:8000/api/v1/incidents \
  -H "Authorization: Bearer $ID_TOKEN" -H "Content-Type: application/json" \
  -d '{"title": "Burst main on MG Road", "description": "Water on the carriageway.",
       "incident_type": "water-pipeline-leakage", "department": "Water Management",
       "severity": "critical", "situation": "escalating",
       "latitude": 13.0827, "longitude": 80.2707, "location_accuracy_m": 8,
       "location_description": "MG Road near bus stop"}'

curl -X PATCH http://127.0.0.1:8000/api/v1/incidents/<id>/status \
  -H "Authorization: Bearer $ID_TOKEN" -H "Content-Type: application/json" \
  -d '{"status": "VERIFIED", "note": "Confirmed on site."}'
```

Request rules:

* `latitude` -90..90 and `longitude` -180..180 (EPSG:4326; `0, 0` is rejected). Required for
  incidents, optional for planned work (both or neither).
* Department: `department_id`, or `department` as a code (`WATER`) or name (`Water Management`).
* Enum values in any case; category IDs like `water-pipeline-leakage` become
  `WATER_PIPELINE_LEAKAGE`.
* Planned work: `planned_start` and `planned_end` with a time zone, end after start. Instead of
  `planned_end`, `expected_duration` (`under_1h`, `1_4h`, `4_8h`, `about_1d`, `multi_day`)
  books 1, 4, 8, 24 or 72 hours.
* `evidence` (optional, up to 10): `[{"file_url", "file_type", "file_size", "captured_at"}]`.
  References only; uploading files is a later phase.

Status changes (anything else answers `409 invalid_status_transition`):

```
Incident:      REPORTED -> UNDER_REVIEW | VERIFIED | REJECTED
               UNDER_REVIEW -> VERIFIED | REJECTED
               VERIFIED -> IN_PROGRESS | RESOLVED | REJECTED
               IN_PROGRESS -> RESOLVED          RESOLVED -> CLOSED | IN_PROGRESS (reopen)
               REJECTED -> CLOSED | UNDER_REVIEW
Planned work:  PENDING -> UNDER_REVIEW | APPROVED | REJECTED
               UNDER_REVIEW -> APPROVED | REJECTED
               APPROVED -> IN_PROGRESS          IN_PROGRESS -> COMPLETED
```

Every submission and status change adds an `audit_logs` row: actor, record, action
(`INCIDENT_SUBMITTED`, `INCIDENT_STATUS_CHANGED`, `PLANNED_WORK_SUBMITTED`,
`PLANNED_WORK_STATUS_CHANGED`), previous and new status, the optional note, and the time.

## GIS and map data

### Data sources: real versus simulated

Every infrastructure row records its `data_source`, and imports are always stored
`UNVERIFIED`:

| `data_source`     | What it is                                              | Reliability | Who sees it            |
| ----------------- | ------------------------------------------------------- | ----------- | ---------------------- |
| `OPENSTREETMAP`   | Real public map data, © OpenStreetMap contributors (ODbL) | MEDIUM    | Every signed-in user   |
| `SIMULATED`       | **Synthetic sample data** for the prototype, not real    | LOW         | Owning department + central admins |
| anything else (e.g. `OFFICIAL:CMWSSB`) | An imported official/other dataset | as given / UNKNOWN | Owning department + central admins |

OpenStreetMap is **not** a utility register: it has roads, places and whatever infrastructure
mappers tagged (some substations, a transmission line, water towers, drains), never a
complete water pipeline or electricity distribution network. Where no official data exists,
`data/simulated/chennai_simulated_assets.geojson` provides clearly labelled samples: every
name starts with `[SIMULATED]`, `attributes.simulated` is `true`, a disclaimer is attached,
and API responses carry `properties.simulated: true`. The shapes are random (fixed seed), do
not trace real pipes, and no electricity network connections are generated.

### Chennai coverage (shipped data)

Area `chennai-central`, bbox `80.22,13.03,80.29,13.09` (about 7.6 x 6.6 km, central Chennai),
OSM snapshot 2026-12-17:

| Layer (`data/osm/chennai-central/`) | Features | Stored as |
| --- | --- | --- |
| `roads.geojson` (motorway to tertiary) | 1,743 LineStrings | assets, ROAD |
| `intersections.geojson` (junctions of different roads) | 1,104 Points | assets, ROAD (`feature: intersection`) |
| `places.geojson` | 765: 224 hospitals, 162 schools, 126 hotels, 120 public facilities, 93 parks, 40 colleges | `places` table |
| `utilities.geojson` | 51: 17 water, 12 electricity assets, 1 power line, 14 drains, 7 waste | assets |
| `data/simulated/chennai_simulated_assets.geojson` | 38 SIMULATED: 6 water mains, 7 water assets, 2 drains, 8 transformers, 10 waste points, 1 transfer station, 2 waste routes, 2 road work zones | assets |

### Loading data

```bash
python -m app.gis.cli load-demo            # import everything above (needs DATABASE_URL)
python -m app.gis.cli fetch-osm            # re-download another area / refresh (cached)
python -m app.gis.cli fetch-osm --area chennai-south --bbox 80.20,12.95,80.27,13.03
python -m app.gis.cli generate-simulated   # rewrite the simulated sample file
python -m app.gis.cli import-geojson my.geojson --data-source OFFICIAL:CMWSSB
```

`fetch-osm` sends three Overpass queries per area with an identifying User-Agent, retries a
busy server twice with a pause, and caches raw responses in `data/osm/<area>/raw/`
(git-ignored); it does not download again unless `--refresh`. Re-importing is safe: existing
asset codes are skipped as duplicates and places are refreshed in place.

GeoJSON import rules (CLI and API): a FeatureCollection in EPSG:4326 (a `crs` naming another
system rejects the file); Point, LineString, Polygon and their Multi forms; coordinates in
range, polygons closed and not self-intersecting (altitude is dropped); each feature needs
`asset_code`, `name` and `category` (`department` defaults from the category). Other
properties are kept as `attributes`. `verification_status` and `data_source` in a file are
ignored. The report:

```json
{"data_source": "SIMULATED", "total": 38, "imported": 38, "updated": 0,
 "duplicates": 0, "rejected": 0, "errors": []}
```

### GIS endpoints

All need a Firebase ID token. Import is CENTRAL_ADMIN only.

| Endpoint | Returns |
| --- | --- |
| `GET /api/v1/gis/infrastructure?bbox=&category=&department_id=&limit=500&offset=0` | GeoJSON FeatureCollection (+ `total`, `limit`, `offset`, `attribution`) |
| `GET /api/v1/gis/nearby-assets?latitude=&longitude=&radius_m=500&category=&limit=50` | GeoJSON FeatureCollection, nearest first, `properties.distance_m` |
| `GET /api/v1/gis/nearby-places?latitude=&longitude=&radius_m=1000&category=HOSPITAL&category=SCHOOL` | `{center, radius_m, items: [place markers], attribution}` |
| `GET /api/v1/gis/incidents?bbox=&status=&department_id=` | `{items: [incident markers], total, limit, offset}` (same scope as `/incidents`) |
| `POST /api/v1/gis/import/geojson` `{"data_source": "...", "geojson": {...}}` | Import report |

`bbox` is `min_lon,min_lat,max_lon,max_lat`, at most 0.5 degrees across. Radius: up to 5 km
for assets, 10 km for places. Distances are metres on the WGS 84 spheroid (PostGIS
`geography`); candidates are pre-filtered with the GiST index.

Asset feature (`/infrastructure`, `/nearby-assets`):

```json
{"type": "Feature", "id": "…", "geometry": {"type": "LineString", "coordinates": [[80.27, 13.08], …]},
 "properties": {"id": "…", "asset_code": "OSM-W123", "name": "Anna Salai", "category": "ROAD",
   "department_code": "ROADS_TRAFFIC", "data_source": "OPENSTREETMAP", "simulated": false,
   "data_reliability": "MEDIUM", "verification_status": "UNVERIFIED",
   "latitude": 13.08, "longitude": 80.2712, "distance_m": 41.3, "attributes": {"highway": "primary", …}}}
```

Place marker: `{"id", "name", "category", "latitude", "longitude", "distance_m", "address",
"data_source", "source_ref"}`. Incident marker: `{"id", "incident_number", "title",
"department": {"id", "code", "name"}, "severity", "status", "latitude", "longitude",
"reported_at"}`.

### Using it in the mobile app (react-native-maps)

```tsx
<MapView initialRegion={region}>
  <Geojson geojson={infrastructure} strokeColor="#1565c0" fillColor="rgba(21,101,192,0.2)" />
  {incidents.items.map((i) => (
    <Marker key={i.id} coordinate={{ latitude: i.latitude, longitude: i.longitude }} title={i.incident_number} />
  ))}
</MapView>
```

Show the `attribution` string on the map when it is present (ODbL requirement), and badge
features with `properties.simulated === true` as "Sample data".

## Shared urban state and dependency graph

Read-only views built from the existing tables on every request; nothing is copied into a
second store. Every endpoint needs a Firebase ID token and returns only what the caller may see
anyway: assets = public map data + own department (central admins: all); incidents and planned
works = own submissions (field workers) / own department (department admins) / all (central).

| Endpoint | Returns |
| --- | --- |
| `GET /api/v1/urban-state/overview` | Incident, planned-work and asset counts, per-department summaries, reliability summary |
| `GET /api/v1/urban-state/entities?entity_type=&department=&reliability=&active_only=&include_simulated=&limit=50&offset=0` | Assets, incidents and planned works as one list, most recently updated first |
| `GET /api/v1/dependency-graph/{entity_id}?radius_m=100` | Graph nodes and edges around an asset, incident or planned work |
| `GET /api/v1/incidents/{incident_id}/potential-impacts?radius_m=200&place_radius_m=500` | Nearby infrastructure and important places, dependencies, potentially affected entities |

Code: `app/services/urban_state.py`, `reliability.py`, `dependency_graph.py`,
`impact_service.py`; `app/gis/dependencies.py`; endpoints in
`app/api/v1/endpoints/urban_state.py` and `incidents.py`.

### Reliability classification

Each record gets one `reliability.status` with the `reasons`, `data_source`,
`source_timestamp` (last update) and `verified_at` behind it. It is a category, not a score.
First matching rule wins:

| Status | When |
| --- | --- |
| `SIMULATED` | `data_source` is `SIMULATED`. Always wins: sample data is never shown as real or verified. |
| `UNKNOWN` | Data source, last-updated timestamp or GPS location is missing. |
| `OUTDATED` | Asset marked OUTDATED or not verified/updated for 365 days; open incident not updated for 7 days; open planned work not updated for 30 days or still open after its planned end. Closed records are never outdated. |
| `VERIFIED` | A recorded verification exists: an asset marked VERIFIED (with `last_verified_at`); for incidents and planned works, a decided VERIFIED `verifications` row or an admin's audited status change to VERIFIED / APPROVED. |
| `UNVERIFIED` | Everything else that is real: field reports, OpenStreetMap data, department submissions, disputed assets. |

A field report is never verified by being submitted. Incident `data_source` is
`FIELD_REPORT` (has a reporter) or `AUTOMATED_SOURCE`; planned work is
`DEPARTMENT_SUBMISSION`.

### Dependency graph

A NetworkX `MultiDiGraph` built per request around one entity. Nodes are shared-state records
(entity ID, type, department, location, verification status, data source, reliability). Edges
exist only for a supported relationship, and each states its `basis`:

| `relationship_type` | `basis` | Meaning |
| --- | --- | --- |
| `SPATIAL_PROXIMITY` | `SPATIAL` | Within `radius_m` (PostGIS). Nearby only, **not** a connection or dependency. Centre → asset only; nearby assets are never linked to each other. |
| `WITHIN_AFFECTED_AREA` | `SPATIAL` | The asset intersects the area drawn on the incident. |
| `DEPENDS_ON` | `CONFIRMED` / `ASSUMED` / `SIMULATED` | Declared in `data/dependencies/explicit_dependencies.json` (dependent → supplier). Never inferred from distance. |

Declared dependencies are checked before use: if either asset is SIMULATED the basis is
`SIMULATED`; `CONFIRMED` without an `evidence` reference is reported as `ASSUMED`. The shipped
file only links simulated sample assets, so it demonstrates the format without claiming real
relationships. Dependencies whose other asset the caller may not see are left out and counted
in `omitted_relationships` (without saying which).

```json
{"dependencies": [
  {"dependent": "PS-012", "depends_on": "TRF-104", "dependency_type": "POWER_SUPPLY",
   "basis": "CONFIRMED", "evidence": "Feeder map 2026-03, sheet 4", "note": "Feeds the pumps"}
]}
```

### Potential impacts of an incident

Reads the incident's location, finds visible assets within `radius_m` and inside its drawn
area, important places (hospitals, schools, colleges, public facilities, parks) within
`place_radius_m`, and assets with a declared dependency on a nearby asset (one hop only; no
cascading prediction). Every item is a **candidate for assessment**: nothing is reported as
damaged or disrupted.

### Response examples (illustrative values)

`GET /api/v1/urban-state/overview`

```json
{"generated_at": "2026-12-17T10:00:00Z", "scope": "CITY",
 "incidents": {"total": 5, "active": 5, "by_status": {"REPORTED": 4, "VERIFIED": 1}},
 "planned_work": {"total": 1, "active": 1, "by_status": {"PENDING": 1}},
 "infrastructure": {"total": 42, "by_category": {"ROAD": 3, "WATER_ASSET": 9, "…": 0},
   "by_data_source": {"OPENSTREETMAP": 1, "SIMULATED": 38, "OFFICIAL:CMWSSB": 3}, "simulated": 38},
 "departments": [{"department": {"id": "…", "code": "WATER", "name": "Water Management"},
   "incidents": {"total": 4, "active": 4}, "planned_work": {"total": 1, "active": 1},
   "infrastructure_assets": 17,
   "reliability": {"VERIFIED": 1, "UNVERIFIED": 3, "SIMULATED": 15, "OUTDATED": 1, "UNKNOWN": 1}}],
 "reliability": {"overall": {"VERIFIED": 2, "UNVERIFIED": 6, "SIMULATED": 38, "OUTDATED": 1, "UNKNOWN": 1},
   "by_entity_type": {"INFRASTRUCTURE_ASSET": {"…": 0}, "INCIDENT": {"…": 0}, "PLANNED_WORK": {"…": 0}}},
 "notes": ["Counts include only records you are allowed to see.", "…"]}
```

`GET /api/v1/urban-state/entities` item:

```json
{"entity_id": "…", "entity_type": "INCIDENT", "reference": "INC-000014",
 "name": "Burst main on MG Road", "category": "WATER_PIPELINE_LEAKAGE",
 "department": {"id": "…", "code": "WATER", "name": "Water Management"},
 "status": "REPORTED", "is_active": true, "location": {"latitude": 13.0827, "longitude": 80.2707},
 "data_source": "FIELD_REPORT", "verification_status": "UNVERIFIED",
 "last_updated": "2026-12-17T09:41:00Z",
 "reliability": {"status": "UNVERIFIED", "simulated": false,
   "reasons": ["Field report; not yet verified."], "data_source": "FIELD_REPORT",
   "source_timestamp": "2026-12-17T09:41:00Z", "verified_at": null},
 "severity": "HIGH", "source_reliability": null, "planned_start": null, "planned_end": null}
```

Assets have `"status": null` (the register holds no operational status) and
`source_reliability` (HIGH/MEDIUM/LOW/UNKNOWN as recorded for the source). Records without GPS
have `"location": null` and reliability `UNKNOWN`.

`GET /api/v1/dependency-graph/{id}`:

```json
{"entity_id": "…TRF", "entity_type": "INFRASTRUCTURE_ASSET", "radius_m": 50, "location_available": true,
 "nodes": [{"entity_id": "…TRF", "reference": "SIM-ELE-TRF-002", "is_center": true, "data_source": "SIMULATED",
            "reliability": {"status": "SIMULATED", "simulated": true, "…": "…"}, "…": "…"},
           {"entity_id": "…RD", "reference": "OSM-W123", "is_center": false, "…": "…"}],
 "edges": [
   {"source": "…TRF", "target": "…RD", "relationship_type": "SPATIAL_PROXIMITY", "basis": "SPATIAL",
    "distance_m": 27.6, "dependency_type": null, "evidence": null,
    "explanation": "About 28 m away (search radius 50 m). Spatial proximity only: not evidence of a physical connection or dependency."},
   {"source": "…PUMP", "target": "…TRF", "relationship_type": "DEPENDS_ON", "basis": "SIMULATED",
    "distance_m": null, "dependency_type": "POWER_SUPPLY", "evidence": null,
    "explanation": "Simulated POWER_SUPPLY dependency between sample assets: not a real relationship. …"}],
 "summary": {"nodes": 3, "edges": 2, "by_relationship_type": {"DEPENDS_ON": 1, "SPATIAL_PROXIMITY": 1},
             "by_basis": {"SIMULATED": 1, "SPATIAL": 1}},
 "omitted_relationships": 0, "notes": ["SPATIAL_PROXIMITY means only that …", "…"]}
```

`GET /api/v1/incidents/{id}/potential-impacts` (lists abridged):

```json
{"incident_id": "…", "incident_number": "INC-000014", "incident": {"…": "shared-state record"},
 "location_available": true, "search": {"asset_radius_m": 200, "place_radius_m": 500},
 "nearby_infrastructure": [
   {"incident_id": "…", "entity_id": "…", "entity_type": "INFRASTRUCTURE_ASSET", "reference": "OSM-W123",
    "name": "Anna Salai", "category": "ROAD",
    "department": {"id": "…", "code": "ROADS_TRAFFIC", "name": "Roads and Traffic"},
    "relationship_type": "SPATIAL_PROXIMITY", "relationship_basis": "SPATIAL", "distance_meters": 22.1,
    "via_entity_id": null, "verification_status": "UNVERIFIED", "data_source": "OPENSTREETMAP",
    "reliability": {"status": "UNVERIFIED", "simulated": false,
      "reasons": ["Public map data (OpenStreetMap); not verified on site."], "…": "…"},
    "explanation": "About 22 m away (search radius 200 m). Spatial proximity only: not evidence of a physical connection or dependency."}],
 "nearby_important_places": [
   {"entity_type": "PLACE", "reference": "node/6928752799", "name": "Government General Hospital",
    "category": "HOSPITAL", "department": null, "relationship_type": "NEAR_IMPORTANT_PLACE",
    "relationship_basis": "SPATIAL", "distance_meters": 61.0, "data_source": "OPENSTREETMAP",
    "verification_status": "UNVERIFIED",
    "explanation": "Hospital about 61 m from the reported location. Proximity only.", "…": "…"}],
 "confirmed_dependencies": [],
 "unconfirmed_dependencies": [
   {"dependent_entity_id": "…", "dependent_reference": "SIM-WTR-AST-005",
    "depends_on_entity_id": "…", "depends_on_reference": "SIM-ELE-TRF-002",
    "dependency_type": "POWER_SUPPLY", "basis": "SIMULATED", "evidence": null, "explanation": "…"}],
 "potentially_affected": ["… all of the above as one list, including",
   {"entity_type": "INFRASTRUCTURE_ASSET", "reference": "SIM-WTR-AST-005",
    "relationship_type": "DEPENDS_ON_NEARBY_ASSET", "relationship_basis": "SIMULATED",
    "distance_meters": null, "via_entity_id": "…TRF",
    "explanation": "Depends on SIM-ELE-TRF-002, which is near the incident. Simulated POWER_SUPPLY dependency …", "…": "…"}],
 "summary": {"potentially_affected": 4, "nearby_infrastructure": 2, "nearby_important_places": 1,
   "dependents": 1, "by_department": {"ELECTRICITY": 1, "NONE": 1, "ROADS_TRAFFIC": 1, "WATER": 1},
   "by_reliability": {"SIMULATED": 2, "UNVERIFIED": 2}},
 "omitted_relationships": 0,
 "attribution": "© OpenStreetMap contributors, ODbL 1.0 (https://www.openstreetmap.org/copyright)",
 "notes": ["Potential impacts only. … none has been confirmed as damaged or disrupted. …", "…"]}
```

For the app: badge `reliability.simulated === true` as "Sample data", show
`reliability.status` with its `reasons`, and present `potentially_affected` as "may be affected
— needs assessment", never as confirmed damage.

## Incident intelligence (Phase 09-10)

Advisory analysis for department and central administrators (`SUBMISSION_REVIEW`, within their
scope). It never changes an incident or takes an operational decision.

| Endpoint | Purpose |
| --- | --- |
| `POST /api/v1/intelligence/incidents/{id}/analyze?radius_m=200&place_radius_m=500&max_depth=2&force_refresh=false` | Run and store a new analysis (201) |
| `GET /api/v1/intelligence/incidents/{id}/analyses` | History, newest first |
| `GET /api/v1/intelligence/analyses/{analysis_id}` | One stored analysis, with the report it used (`sources_used.report`) |
| `POST /api/v1/intelligence/analyses/{analysis_id}/review` `{"decision": "ACCEPTED" \| "CORRECTED" \| "REJECTED", "corrected_category": "...", "notes": "..."}` | Administrator review of the classification (once; 409 after) |
| `GET /api/v1/intelligence/incidents/{id}/analysis` | The incident and its latest analysis visible to the reader, with `state` (any role that may view the incident; field workers: their own reports) |
| `GET /api/v1/intelligence/analyses/recent?limit=10` | Latest analysis of each recent incident in the reader's scope, plus analyses still running (dashboard) |

Code: `app/intelligence/` (`classification.py`, `gemini.py`, `cascade.py`, `assessment.py`,
`service.py`), table `incident_analyses` (migration 0007).

**Automatic analysis on submission.** `POST /api/v1/incidents` saves the incident, answers
`201` at once, then analyses it in a FastAPI background task with its own database session
(`service.run_scheduled`). The run uses the incident department's view of the data (public
records plus that department's own) and is stored with `requested_by: null` and visibility
`DEPARTMENT:<incident department>`. Audit entries track it: `INCIDENT_ANALYSIS_SCHEDULED`,
then `INCIDENT_ANALYZED` or `INCIDENT_ANALYSIS_FAILED` (actor null). A failure never affects
the saved incident. Set `AUTO_ANALYZE_INCIDENTS=false` to switch it off.

`GET /intelligence/incidents/{id}/analysis` returns `state`:

| `state` | Meaning |
| --- | --- |
| `COMPLETED` | `analysis` holds the latest analysis built within the reader's visibility |
| `PENDING` | Scheduled less than 5 minutes ago and not finished: poll after `poll_after_seconds` |
| `FAILED` | The automatic run failed, or did not finish within 5 minutes (e.g. server restart) |
| `NOT_ANALYSED` | No analysis has been run |
| `RESTRICTED` | An analysis exists but was built from records outside the reader's visibility (e.g. a water field worker reporting for Electricity) |

`can_request_analysis` tells the app whether to offer "Run analysis" (department admins of the
incident's department and central admins; `POST .../analyze` still enforces it). Each
recommended action carries `reason` and `evidence` (analyses stored before this change have
`reason: null`).

**What is AI and what is not.** Gemini only interprets the report text (title, description,
department, type, severity, situation, location description, whether GPS exists). It receives
no infrastructure, coordinates or reporter identity, must answer `UNKNOWN` for anything not
stated, and its JSON is validated strictly (unknown keys, departments or categories are
rejected). Its output appears only under `ai_interpretation` and in list items marked
`"source": "AI"`. Category, impacts, confidence and risk are deterministic; the AI category is
used only when the rules find none (`category_source: "AI"`).

**Gemini failures.** No key, timeout, HTTP error, blocked or invalid JSON: the analysis is
stored as `COMPLETED_WITHOUT_AI` with `ai_interpretation.status` `NOT_CONFIGURED`,
`UNAVAILABLE` or `INVALID_RESPONSE` and the reason, and `result: null`. A later analysis of an
unchanged report (same fields, same model) reuses the stored interpretation (`REUSED`) instead
of calling Gemini again, unless `force_refresh=true`.

**Impact statuses.** `CONFIRMED` (verified incident whose drawn area covers a real asset),
`POTENTIAL` (real data: measured proximity, reported condition, confirmed dependency chain),
`UNVERIFIED` (simulated, outdated or unknown-quality data, or an assumed dependency),
`UNKNOWN` (a rule's condition, e.g. flooding or obstruction, is not mentioned: it is a question
to ask). Sources: `GIS`, `DEPENDENCY_CONFIG` (declared chains, up to `max_depth`) and `RULE`
(cross-department rules in `cascade.RULES`).

**Confidence and risk** are documented rule tables in `app/intelligence/assessment.py`. The
`heuristic_confidence_score` is a weighted prototype heuristic, not a calibrated probability.
Risk is a points total (severity, other departments, hospitals/schools nearby, confirmed
impacts, escalation, emergency words); CRITICAL, CRITICAL severity or emergency words set
`requires_immediate_human_review`.

**Visibility.** Results list infrastructure, so each analysis records whose data it was built
from (`CITY` or `DEPARTMENT:<id>`). Department admins only see analyses built within their own
department's visibility.

Abridged response:

```json
{"analysis_id": "…", "incident_id": "…", "incident_number": "INC-000014",
 "analysis_status": "COMPLETED", "model_name": "gemini-2.5-flash",
 "detected_category": "PIPELINE_LEAKAGE", "category_source": "INCIDENT_TYPE",
 "primary_department": "WATER",
 "affected_departments": [{"department": "ROADS_TRAFFIC", "status": "POTENTIAL",
   "impact_ids": ["I001", "I003"], "sources": ["GIS", "RULE"]}],
 "confirmed_impacts": [], "unverified_impacts": [],
 "potential_impacts": [{"impact_id": "I003", "order": 2, "status": "POTENTIAL",
   "confidence_level": "MEDIUM", "source": "RULE", "rule_id": "WATER_TO_ROAD_SURFACE",
   "department": "ROADS_TRAFFIC", "entity": {"reference": "OSM-W123", "name": "Anna Salai", "…": "…"},
   "distance_meters": 22.1, "path": ["INC-000014", "OSM-W123"],
   "evidence": ["About 22 m away …", "The report mentions: flood."],
   "explanation": "Road operations on Anna Salai may be affected if flooding or excavation is confirmed.",
   "verification_action": "Confirm on site whether water or excavation affects the carriageway of Anna Salai."}],
 "unknown_impacts": [{"rule_id": "OBSTRUCTION_TO_TRAFFIC", "status": "UNKNOWN", "…": "…"}],
 "risk_level": "HIGH", "confidence_level": "MEDIUM", "heuristic_confidence_score": 0.58,
 "requires_immediate_human_review": false,
 "evidence": [{"type": "INCIDENT_REPORT", "source": "FIELD_REPORT", "detail": "…"}],
 "missing_information": [{"item": "On-site verification of the incident", "source": "RULE"},
   {"item": "Size of the leak", "source": "AI"}],
 "recommended_verification_actions": [{"action": "Verify the incident on site …", "source": "RULE", "impact_id": null}],
 "explanation": "Category PIPELINE_LEAKAGE (from incident type). 4 possible impact(s): …",
 "ai_interpretation": {"status": "SUCCEEDED", "label": "AI-generated interpretation …", "result": {"…": "…"}},
 "review": {"status": "PENDING_REVIEW", "…": null}, "analyzed_at": "2026-12-17T10:00:00Z"}
```

## Central decision agent (Phase 11)

One agent, `UrbanATCDecisionAgent` (`app/intelligence/decision_agent.py`), analyses and
coordinates all four departments. There are no per-department agents: department knowledge is
data (playbooks and rules) inside one deterministic engine. Built once at startup
(`app.state.decision_agent`). It **recommends only**: every decision has
`execution_status: "NOT_EXECUTED"`, `human_review_required: true` and review status `PENDING`
(the approval workflow arrives in the next phase).

| Endpoint (`SUBMISSION_REVIEW`, within scope) | Purpose |
| --- | --- |
| `POST /api/v1/decision-agent/incidents/{id}/decide` | Coordinated decision for an incident (201, stored) |
| `POST /api/v1/decision-agent/planned-works/{id}/analyze` | Preflight coordination of planned work (201, stored; never approves or rejects) |
| `GET /api/v1/decision-agent/decisions/{decision_id}` | One stored decision |
| `GET /api/v1/decision-agent/incidents/{id}/decisions` | Incident decision history, newest first |
| `GET /api/v1/decision-agent/planned-works/{id}/decisions` | Preflight history, newest first |

`GET /api/v1/intelligence/incidents/{id}/analysis` (the mobile AI Analysis screen) now also
returns `decision`: the latest decision visible to the reader, or `null`.

**How a decision is made.**

| Step | Source | Code |
| --- | --- | --- |
| Incident analysis: classification, Gemini reading of the report, GIS + dependency + rule cascade, confidence, risk | existing Phase 09-10 pipeline, reused | `service.analyze` |
| Overlapping planned works (time window) and active incidents nearby | PostGIS | `decision_agent.nearby_activities` |
| Dataset coverage per department (missing or simulated-only datasets) | shared state | `decision_agent.dataset_coverage` |
| Department playbooks, department involvement, cross-department actions, conflicts, priority rules | deterministic | `decision_rules.py` |
| Plain-language explanation of the finished decision | Gemini (optional) | `decision_explainer.py` |

Planned-work preflight uses the dependency graph around the work zone, important places,
the work's coordination requirements, overlapping works in its time window and active
incidents, through the same engine.

**Department involvement** is graded by evidence, never by proximity alone: `PRIMARY`;
`COORDINATING` (a confirmed or potential impact backed by real data: reported condition,
declared dependency, stated requirement, overlapping activity); `VERIFY_ONLY` (only simulated,
assumed or outdated data suggests an impact, so the department is asked to confirm the data).
Assets that are merely nearby, and rules whose condition the report does not mention
(`UNKNOWN`), involve nobody; they become on-site checks and missing information.

**Conflicts** (for example water repair vs electrical safety, work zone vs traffic and
hospital access, planned work overlapping an incident, resurfacing vs buried-utility work,
power shutdown vs dependent assets) list their options with what each protects and
compromises. The preferred option is the one whose most important compromise is least
important under this fixed order: `LIFE_SAFETY` > `CRITICAL_FACILITIES` >
`CRITICAL_INFRASTRUCTURE` > `INCIDENT_CONTAINMENT` > `PUBLIC_SERVICE_CONTINUITY` >
`SCHEDULE_CONVENIENCE`. It is a stated rule, not an optimisation, and conflicts touching the
first two criteria require human review. A preferred sequence is written into the actions'
`depends_on`.

**Gemini** only explains the decision already made (`ai_explanation`). It receives the
decision facts without coordinates or personal data, cannot add or change actions (rationales
for unknown action IDs are discarded), and any failure leaves the rule-based decision intact
with `ai_explanation.status` `NOT_CONFIGURED`, `UNAVAILABLE` or `INVALID_RESPONSE`.

**Storage.** Table `agent_decisions` (migration 0008): one row per run (history), the full
validated `decision_result` (JSONB), `decision_type`, the incident or planned work (a check
constraint allows exactly the one matching the type), `source_analysis_id`, `risk_level`,
`immediate_review_required`, `model_name`, `ai_status`, `visibility` and `review_status`
(`PENDING`). Each run is audited as `AGENT_DECISION_GENERATED`. Visibility works as for
analyses: department admins see only decisions built within their own visibility.

## Multi-incident management

Prepares the many open incidents for coordinated decision-making. It reads existing tables
only (`incidents`, `incident_analyses`, `agent_decisions`, `audit_logs`): no new table, no
migration, and listing never analyses, decides, merges or changes anything.

| Endpoint | Who | Returns |
| --- | --- | --- |
| `GET /api/v1/incidents` | Everyone, within scope | `Page[IncidentOut]`, newest first (default: every status) |
| `GET /api/v1/decision-agent/incidents` | `SUBMISSION_REVIEW`, within scope | The unified list for the central agent (default: unresolved) |

Both take the same filters (`app/api/deps.py: incident_filters`, validated by
`IncidentFilters.build`). Repeat a list parameter to match any of its values.

| Parameter | Meaning |
| --- | --- |
| `lifecycle` | `PENDING` (REPORTED, UNDER_REVIEW), `ACTIVE` (VERIFIED, ANALYZING, PLAN_PENDING, APPROVED, IN_PROGRESS), `UNRESOLVED` (both), `CLOSED` (RESOLVED, REJECTED, CLOSED), `ALL` |
| `status` | Exact statuses. Given without `lifecycle`, the statuses alone decide |
| `department` / `department_id` | Department codes (`WATER`, `ROADS_TRAFFIC`, `ELECTRICITY`, `WASTE_MANAGEMENT`) or IDs |
| `severity` | `LOW`, `MEDIUM`, `HIGH`, `CRITICAL` |
| `reported_from` / `reported_to` | ISO 8601 date-time, or a date (`2026-12-17`: the whole UTC day, inclusive) |
| `bbox` | `min_lon,min_lat,max_lon,max_lat`: incidents whose point or drawn area meets the box |
| `latitude` + `longitude` + `radius_m` | Incidents whose point or drawn area is within `radius_m` (at most 20 000) |
| `sort` (decision list) | `newest` (default), `oldest`, `severity` (critical first), `distance` (needs a location filter) |
| `limit` / `offset` | 1-200 (default 50) / 0+ |

Invalid combinations answer `422` with a specific code: `invalid_date`, `invalid_date_range`,
`status_outside_lifecycle`, `incomplete_location_filter`, `invalid_location`, `invalid_radius`,
`invalid_bbox`, `conflicting_location_filters` (bbox and point together),
`distance_sort_needs_location`; malformed values give `validation_error`.

Each entry of the decision list (`app/schemas/multi_incident.py`):

* `incident`: the same `IncidentOut` as `GET /incidents`; `lifecycle`; `distance_m` with a
  location filter.
* `analysis_state`: `COMPLETED`, `INCOMPLETE` (an analysis exists but lacks fields or holds
  unknown values, listed in `analysis_issues`), `PENDING`, `FAILED`, `NOT_ANALYSED` or
  `RESTRICTED` (built from records outside your access). `analysis` is a snapshot of the latest
  visible analysis (category, departments, risk, confidence, review status, `stale` when the
  incident changed afterwards). A malformed stored analysis never fails the list.
* `latest_decision`: the central agent's latest visible decision, or `null`.
* `possible_duplicates`: other unresolved incidents of the same department within 100 m and
  24 h. They are flagged only, never merged or hidden: only an administrator can decide that
  two reports are one incident.
* `ready_for_decision` and `readiness_notes`: whether a complete, current, non-rejected
  analysis exists. When it does not, the central agent can still decide; it runs a new
  analysis first.

The response also carries `total`, the applied `filters`, a `summary` (counts by status,
department and lifecycle over all matches, not only the page) and `notes`. Each incident
appears once: analyses, decisions and audit events are read in separate batch queries (a
fixed nine queries per page), never joined into the incident rows.

```bash
curl -G http://127.0.0.1:8000/api/v1/decision-agent/incidents \
  -H "Authorization: Bearer $ID_TOKEN" \
  -d department=WATER -d department=ROADS_TRAFFIC -d severity=CRITICAL -d severity=HIGH \
  -d reported_from=2026-12-01 -d latitude=13.0827 -d longitude=80.2707 -d radius_m=2000 \
  -d sort=distance
```

`GET /api/v1/intelligence/analyses/recent` remains the dashboard feed of recent analyses
(analysis-centred); the decision list is incident-centred.

## Multi-incident prioritisation

The central agent ranks every open incident in your scope against the others
(`UrbanATCDecisionAgent.prioritise_incidents`; rules in `app/intelligence/priority_rules.py`).
It is not another agent and calls no AI: it reuses the stored analyses (Phases 09-10) and the
agent's own decisions (Phase 11), through the multi-incident list above. Nothing is executed,
and an incident's own `priority` (set by coordinators) is never changed.

| Endpoint (`SUBMISSION_REVIEW`, within scope) | Purpose |
| --- | --- |
| `POST /api/v1/decision-agent/prioritisations` | Rank every incident matching the filters (default: unresolved) and store the run (201) |
| `GET /api/v1/decision-agent/prioritisations/latest?level=&needs_assessment=` | The newest unfiltered run of your visibility, in rank order (404 `not_prioritised` before the first) |
| `GET /api/v1/decision-agent/prioritisations/{run_id}` | One stored run, in rank order |
| `GET /api/v1/decision-agent/prioritisations` | Run history, newest first |
| `GET /api/v1/decision-agent/incidents/{id}/priority` | An incident's entry in the newest run |

`POST` takes the same filters as the incident lists (department, lifecycle, severity, dates,
location); at most 1000 incidents per run (`422 too_many_incidents`).

**Score.** `score = 100 × Σ(weight × value) / Σ weights`, one value from 0 to 1 per factor. It
is a relative ordering score from stated rules, **not a probability** and not calibrated.

| Factor | Weight | Value |
| --- | --- | --- |
| Severity | 15 | Reported LOW 0, MEDIUM 0.33, HIGH 0.67, CRITICAL 1 |
| Human safety | 25 | Emergency words in the report 1.0; a life-safety cross-department rule backed by real data (water near electrical equipment, digging near cables, dark signals) or a life-safety conflict in the agent's decision 0.75; a public-hazard category 0.5; none of these 0 |
| Affected population | 10 | No population data source exists: always UNKNOWN (scale ready for one) |
| Critical facilities | 15 | Hospital ≤ 200 m 1.0, farther 0.8; school, college, public facility ≤ 200 m 0.6, farther 0.4 |
| Cross-department impact | 10 | Departments the agent would involve as COORDINATING (proximity alone never counts): 1 → 0.5, 2 → 0.75, 3+ → 1 |
| Urgency | 15 | ESCALATING 1, ONGOING 0.6, CONTAINED 0.2; +0.25 unreviewed for 24 h; +0.25 planned work overlapping soon |
| Verified dependencies | 10 | Dependency chains with CONFIRMED basis and real data: 1 → 0.5, 2 → 0.75, 3+ → 1 |

**Missing information is never estimated.** Each factor is `KNOWN`, `PARTIAL` (simulated,
assumed or unreported parts are left out) or `UNKNOWN` (no analysis, no places dataset, no
dependency configuration, no population data), with the reason. Unknowns add nothing to
`score` and their full weight to `score_upper`, the score if every unknown were at its maximum.
An analysis is used only when complete and not rejected; a decision only when not older than
the incident's last change. A malformed stored result makes that factor UNKNOWN, never an error.

**Level** from the score: `CRITICAL` ≥ 60, `HIGH` ≥ 40, `MEDIUM` ≥ 20, else `LOW`. Safety rules
can only raise it: emergency words with CRITICAL severity or ESCALATING → CRITICAL; emergency
words, a life-safety rule backed by real data or a life-safety conflict in the agent's decision
(`LIFE_SAFETY_RISK`), immediate review required by the analysis, or CRITICAL severity → at
least HIGH; human safety unknown → at least MEDIUM. Each applied rule is listed with its effect.

**Data reliability and freshness** add or remove no points, so poor data never pushes an
emergency down the list. They decide which evidence counts (above) and the ranking
`confidence` (report verified, analysis confidence and staleness, freshness of the incident,
share of the weight known); `needs_assessment` flags entries whose rank rests on missing
evidence.

**Ranking:** effective level (an administrator's override, else the computed level), then human
safety (the factor's known value: within a level, risks to people come first), then score, then
`score_upper`, then reported earlier, then incident number.
Each entry carries `ranking_reason` (why it is above the next and below the previous one) and
`reasoning` (contributions, rules, unknowns, confidence, possible duplicates).

**Configuration:** `PRIORITY_WEIGHTS` and `PRIORITY_THRESHOLDS` (JSON, partial overrides; see
`.env.example`), validated at startup. Each run stores the configuration used and its
fingerprint.

**Storage** (migration 0009): `priority_runs` (who, visibility, filters, configuration, counts)
and `incident_priorities` (rank, level, score, `score_upper`, confidence, `needs_assessment`,
the analysis and decision used, and the full validated entry as JSONB). Runs are audited as
`INCIDENTS_PRIORITISED`. Department admins only read runs built within their own visibility;
"latest" ignores filtered runs.

## Emergency escalation and priority explanation

Deterministic rules (`app/intelligence/escalation_rules.py`) flag incidents that need
**immediate administrator attention**. Gemini never decides an escalation: it can only explain
the evidence afterwards. Rules are checked on every prioritisation run, and for one incident
right after its automatic analysis (whether the analysis succeeded or failed). When
`AUTO_ANALYZE_INCIDENTS` is off, they are checked at submission instead. Human safety comes
first.

| Rule | Level | When |
| --- | --- | --- |
| `LIFE_THREAT_REPORTED` | EMERGENCY | The report contains emergency words: fire, smoke, explosion, electrocution, live wire, injury, trapped, drowning, gas leak or collapse |
| `LIFE_SAFETY_HAZARD` | EMERGENCY | A life-safety cross-department rule backed by real data, or a life-safety conflict in the agent's decision |
| `CRITICAL_PRIORITY` | URGENT | Computed priority CRITICAL |
| `CRITICAL_SEVERITY_REPORTED` | URGENT | Reported severity CRITICAL |
| `IMMEDIATE_REVIEW_REQUIRED` | URGENT | The analysis requires immediate human review |
| `CRITICAL_FACILITY_AT_RISK` | URGENT | A hospital within 200 m (real data) and a computed priority of HIGH or CRITICAL |
| `SAFETY_UNASSESSED` | URGENT | HIGH or CRITICAL severity, and the safety risk cannot be assessed because no usable analysis exists and none is in progress |

**Uncertain data** never suppresses an escalation. The report-based rules apply whether or not
the incident has been analysed or verified, and a missing, failed or rejected analysis is itself
a reason to escalate a serious report. Unverified or simulated data never causes an escalation
on its own; it is listed as a caveat to check.

**Escalations** are stored in `escalation_events`, with at most one OPEN escalation per incident
(a partial unique index). Running the rules again with the same findings creates nothing. A
higher level, or a rule not escalated before, supersedes the open escalation. Each new
escalation is audited as `INCIDENT_ESCALATED` and creates an `EMERGENCY_ESCALATION` notification
for every active central administrator and the incident department's administrators. An
escalation stays OPEN until an administrator acknowledges it.

**Overrides:** an administrator can override an incident's priority level with a mandatory
reason of at least 10 characters.
- Department administrators can override their own department's incidents; central
  administrators can override any incident.
- Nobody can override their own submission, and only unresolved incidents can be overridden.
- A department administrator cannot replace or clear a central administrator's override.
- Lowering a priority below HIGH while an EMERGENCY escalation is unacknowledged is refused
  (`409 escalation_open`).
- The override ranks the incident in later runs (`effective_level`). The computed
  `priority_level`, the incident itself and any escalation are unchanged.

**History:** `priority_changes` records every computed level change, per visibility, with the
factor point changes and the safety rules added or removed. It also records every override set
or cleared, with its author and reason. Overrides are kept in `priority_overrides` and audited
as `PRIORITY_OVERRIDDEN` / `PRIORITY_OVERRIDE_CLEARED`.

**Explanation:** each factor's points and share of the score, its evidence or why it is
unknown, the safety rules, the escalation rules met, the active override and the latest
escalation. It also lists the data affecting the decision, each item with the factors it
affects and the points at stake:
- MISSING: no evidence;
- OUTDATED: the incident changed after it was prioritised, the analysis or decision predates a
  change, or the data is old;
- UNRELIABLE: unverified, simulated, rejected or low-confidence data.

With `include_ai` (the default), the central agent's Gemini step also explains this evidence.
Gemini receives no coordinates, people or override text. The result is labelled AI-generated
and cannot change anything. A narrative naming a priority level not in the facts, or stating a
probability, is rejected. A successful explanation is kept with the entry. Without
`GEMINI_API_KEY` the explanation is deterministic only.

| Endpoint (`SUBMISSION_REVIEW`, within scope) | Purpose |
| --- | --- |
| `GET /api/v1/decision-agent/emergencies?status=&level=` | Escalated incidents, EMERGENCY first then the longest waiting (default: OPEN), with the open counts per level |
| `POST /api/v1/decision-agent/escalations/{id}/acknowledge` | Acknowledge an escalation, with an optional note (`409 escalation_not_open`) |
| `GET /api/v1/decision-agent/incidents/{id}/priority-explanation?include_ai=` | Why the incident has its priority |
| `POST /api/v1/decision-agent/incidents/{id}/priority-override` | Override the level, with a reason (201) |
| `POST /api/v1/decision-agent/incidents/{id}/priority-override/clear` | Remove the override, with a reason |
| `GET /api/v1/decision-agent/incidents/{id}/priority-history` | Changes, overrides and escalations, newest first |

Evidence built from records outside your visibility is withheld from escalations. The rules met
and their reasons are always shown. Migration 0010 adds the three tables, the
`EMERGENCY_ESCALATION` notification type and `incident_priorities.effective_level` /
`ai_explanation`.

## Cross-department impact coordination

The central agent (`UrbanATCDecisionAgent.coordinate_departments`) works out which of the four
departments (Water Management, Roads & Traffic, Electricity, Waste Management) an incident may
concern, and on what evidence. No separate agent is involved, and nothing is executed.

It reuses three existing pieces:
- the first-order search: PostGIS assets near the incident or inside its drawn area, and
  hospitals, schools, colleges, public facilities and parks within 500 m;
- the dependency graph, with declared dependency chains up to 2 steps;
- the cascade's cross-department rules.

Each finding is in exactly one class:

| Class | Meaning |
| --- | --- |
| `VERIFIED_DEPENDENCY` | A declared dependency with an evidence reference, between real assets. The only class with `connection_established: true`. |
| `SPATIAL_PROXIMITY` | Measured near the incident, or inside its drawn area. Location only: assets are never treated as connected to the incident or to each other because they are close. |
| `POSSIBLE_IMPACT` | A declared dependent of a nearby asset, or a rule whose condition the report mentions. `support_level` is `SUPPORTED` only on real data and a verified dependency chain; otherwise it is `UNVERIFIED`. |
| `UNKNOWN` | Could not be determined. `unknown_reason` is one of the values below. |

The `unknown_reason` values:
- `NO_LOCATION`
- `CONDITION_NOT_REPORTED`
- `DEPENDENCY_NOT_VERIFIED` (declared without evidence)
- `SIMULATED_DEPENDENCY`
- `NO_DEPENDENCY_DATA` (nearby assets with no declared dependency)
- `RELATIONSHIP_NOT_VISIBLE` (outside your access)
- `NO_MAPPED_DATA`

Every finding also carries:
- its evidence: GIS measurement, dependency configuration entry, rule, report text, data
  reliability, dataset coverage or access;
- the findings it rests on;
- its data basis: `REAL`, `SIMULATED`, `MIXED` or `NONE`;
- a verification action.

Each department gets a relevance: `PRIMARY`, `POTENTIALLY_AFFECTED`, `LINKED_BY_DEPENDENCY`
(its asset supplies a possibly affected one), `NEARBY_ONLY`, `UNDETERMINED` or `NOT_INDICATED`.

Results are stored in `impact_coordinations`, with one `impact_findings` row per finding and its
evidence, and audited as `CROSS_DEPARTMENT_IMPACTS_ANALYSED`. The database refuses:
- a `VERIFIED_DEPENDENCY` that is not CONFIRMED between real assets;
- a connection claimed by any other class;
- a `SUPPORTED` impact resting on simulated data.

Every incident decision (`POST .../incidents/{id}/decide`) also runs the analysis. It cites the
result in `cross_department` and `sources_used.impact_coordination_id`. The decision's Gemini
explanation sees only that summary and is told that nearby assets are not connected.

| Endpoint (`SUBMISSION_REVIEW`, within scope) | Purpose |
| --- | --- |
| `POST /api/v1/decision-agent/incidents/{id}/cross-department-impacts` | Run and store the analysis (201) |
| `GET /api/v1/decision-agent/incidents/{id}/cross-department-impacts?finding_class=&department=` | The latest analysis visible to you, findings optionally filtered |
| `GET /api/v1/decision-agent/incidents/{id}/cross-department-impacts/history` | All analyses of the incident, newest first |
| `GET /api/v1/decision-agent/cross-department-impacts?department=&latest_only=` | Stored analyses where the department is primary or potentially relevant |
| `GET /api/v1/decision-agent/cross-department-impacts/{id}?finding_class=&department=` | One stored analysis with its findings and evidence |

Visibility follows the incident analyses. A department administrator's analysis uses only their
department's records, and they cannot read one built from city-wide data (404). Migration 0011
adds the two tables. The tests label their data with pytest markers: `real_data` for
OpenStreetMap, `simulated_data` for the shipped sample, and `fixture_data` for records written
in the test. For example, `pytest -m real_data`.

## Planned-work conflict detection

Finds conflicts between scheduled and ongoing planned works, stores them with their status and
lets administrators manage them. Deterministic rules
(`app/intelligence/conflict_rules.py`); no AI, and nothing is executed.

Activities: planned works that are not COMPLETED, CANCELLED or REJECTED, and either still ahead
of their planned end or IN_PROGRESS. A work still IN_PROGRESS after its planned end has an
unknown end. Works whose schedule passed without starting are listed, not compared.

Reused, not duplicated: the `planned_works` model, PostGIS (one self-join for the distance
between work zones or GPS points, zones intersecting, a point inside a zone), the dependency
graph (`entity_graph` for assets within 50 m of each work or inside its zone; `build_graph`
for declared dependencies between those assets) and the shared urban state records.

A conflict needs a time ground and at least one other ground:

| Ground | CONFIRMED when | Otherwise POTENTIAL when |
| --- | --- | --- |
| `SCHEDULE_OVERLAP` | the recorded schedules overlap | a work's end is unknown (in progress after its planned end) |
| `SCHEDULE_SEQUENCE` | never | surface work first, then excavation at the same place or road |
| `LOCATION_OVERLAP` | drawn zones intersect, or a GPS point lies inside the other's zone | within 50 m (extent not recorded, or zones adjoining) |
| `SAME_ROAD` | both drawn zones cover, or both records name, the same real road segment | each GPS point within 25 m of the same road; or the same road name (not "Unnamed ...") with closures or diversions on both |
| `SERVICE_AREA` | never (no supply-zone boundaries are held) | both declare the same water, power or waste interruption within 500 m |
| `SHARED_INFRASTRUCTURE` | both records name the same real asset code | the asset is only near, or inside the zone of, either work |
| `DEPENDENT_INFRASTRUCTURE` | a CONFIRMED dependency between real assets that both works name, and the work on the supplier declares the matching interruption (`POWER_SUPPLY`/`POWER_SHUTDOWN`, `WATER_SUPPLY`/`WATER_INTERRUPTION`, `ACCESS`/closure or diversion) | anything less: ASSUMED or SIMULATED dependency, asset only nearby, no matching interruption |

The conflict is CONFIRMED only when the schedule overlap and at least one other ground are both
confirmed; every POTENTIAL conflict lists why it is not confirmed. Proximity never confirms an
infrastructure conflict: an asset near a work, or even inside its drawn zone, is only spatially
associated with it, and two nearby assets are never treated as connected. Each conflict explains
every ground with its evidence, and has a severity (`HIGH`/`MEDIUM`/`LOW`) from listed points:
confirmed, dependency, rework risk, closures or shutdowns, two departments, starting within
7 days, both works approved.

Scheduling alternatives, recommended only when the data allows:
- `RESCHEDULE_AFTER` / `RESCHEDULE_BEFORE` a work that has not started, same duration;
- `COMBINE` both works into one window at the shared site.

Every slot starts at least 24 h ahead, keeps a 1-day buffer, is checked against every work
sharing a location, road, service area or asset with the moved work, and never puts excavation
after surface work. No slot is offered when an end is unknown or both works have started, and
`alternatives_note` says why.

Storage: `planned_work_conflicts` holds one row per pair of works (`work_a_id < work_b_id`), and
`work_conflict_events` holds every change. Each detection updates the row:
- a conflict found again keeps its status;
- an acknowledged, resolved or dismissed one whose facts changed (schedules, grounds,
  certainty) is reopened;
- an open or acknowledged one no longer found is CLEARED, with the reason (e.g.
  "PW-000123 is now CANCELLED").

Status: `OPEN` → `ACKNOWLEDGED` / `RESOLVED` / `DISMISSED`; `ACKNOWLEDGED` → `RESOLVED` /
`DISMISSED`; `RESOLVED` / `DISMISSED` → `OPEN` (reopen). Resolutions: `RESCHEDULED`,
`COMBINED`, `COORDINATED`, `ACCEPTED`, optionally with the chosen alternative. They are
recorded only: no planned work is changed. Resolving, dismissing and reopening need a reason of
at least 10 characters. Administrators cannot manage a conflict involving their own submission.
Changes are audited on both works (`PLANNED_WORK_CONFLICT_<EVENT>`). The database refuses:
- an unordered pair;
- a CONFIRMED conflict without a confirmed overlap and a second confirmed ground;
- a resolution on a conflict that is not RESOLVED;
- a decision without its reason.

| Endpoint (`SUBMISSION_REVIEW`) | Purpose |
| --- | --- |
| `POST /api/v1/planned-work-conflicts/detect` `{"work_id": null}` | Detect and store; city-wide (central administrators) or for one work in your scope |
| `GET /api/v1/planned-work-conflicts?status=&certainty=&conflict_type=&severity=&department=&work_id=` | Stored conflicts you can see, open and severe first |
| `GET /api/v1/planned-work-conflicts/{id}` | One conflict with grounds, explanation, alternatives and events |
| `POST /api/v1/planned-work-conflicts/{id}/acknowledge` | `{"note": optional}` |
| `POST /api/v1/planned-work-conflicts/{id}/resolve` | `{"resolution", "note", "alternative_id": optional}` |
| `POST /api/v1/planned-work-conflicts/{id}/dismiss` | `{"note"}` |
| `POST /api/v1/planned-work-conflicts/{id}/reopen` | `{"note"}` |

Detection always runs city-wide as Urban ATC, so stored results do not depend on who ran it. To
read or manage a conflict you need access to both works: central administrators see every
conflict, department administrators those between their own department's works (others: 404;
a run reports how many it found that you cannot see). Other departments' non-public assets are
withheld from department readers' grounds. Migration 0012 adds the two tables.

## Coordinated action plans

The central agent turns its decision for an incident or planned work into **one coordinated
plan** for human approval (`app/intelligence/plan_rules.py`, `app/services/action_plan_service.py`,
migration `0013`).

```
incident / planned work -> UrbanATCDecisionAgent decision (new run, or a stored decision_id)
                        +  current priority: admin override > newest prioritisation > risk level
                        -> plan_rules: dependency-ordered actions (stages run in parallel),
                           schedules, alternatives (conflict options), risks, evidence,
                           missing information, validation
                        -> action_plans (PENDING_APPROVAL) + action_plan_versions (every version)
                           + a PENDING approvals row + audit + PLAN_APPROVAL_REQUIRED notifications
```

| Endpoint | Who | What |
| --- | --- | --- |
| `POST /api/v1/action-plans/generate` | Department / central admin | `{incident_id}` or `{planned_work_id}`, optional `decision_id`. 201 with the plan |
| `GET /api/v1/action-plans` | Admins | Filters: `status` (repeatable), `department`, `incident_id`, `planned_work_id`, `priority_level`; `limit`, `offset` |
| `GET /api/v1/action-plans/{plan_id}` | Admins | The current version |
| `GET /api/v1/action-plans/{plan_id}/history` | Admins | Every version (1 = original AI-generated) and approval requests |

Rules the plan follows:

* **Nothing is approved or executed.** Plans start `PENDING_APPROVAL`; the incident or work is
  not changed. Regenerating a plan that still awaits approval adds a version to it. A plan
  that is `APPROVED` or `UNDER_EXECUTION` is never regenerated (409 `plan_already_approved`):
  changes to it go through adaptive replanning and a new approval.
* **Only the departments the analysis supports take part** (the decision's involved
  departments, plus any department an administrator later gives an action to).
* **Schedules never assume resources.** Incident plans get a policy response target by
  priority (`RESPONSE_TARGET_HOURS`: CRITICAL 1 h, HIGH 4 h, MEDIUM 24 h, LOW 72 h) measured
  from generation; planned-work plans use the work's recorded window. Resource availability is
  always `UNKNOWN` and listed under missing information.
* **Priority says where it came from**: `OVERRIDE`, `PRIORITISATION` (rank, score, run) or
  `DECISION_RISK` (not ranked yet: a validation warning asks for a prioritisation run).
* **AI text is labelled**: `generation.ai_summary` and risks with `source: "AI"` come from
  Gemini's explanation of the decision; Gemini cannot add, remove or reorder actions.
* **Validation**: unknown, self or circular dependencies, duplicate action IDs, actions for a
  department not taking part, empty descriptions and impossible windows are errors (not
  stored). Warnings (emergency without an IMMEDIATE action, past start, unverified or
  simulated data, actions needing on-site verification) are stored with the plan.

Visibility: central administrators see every plan; a department administrator sees the plans
their department takes part in; field workers see none (they receive tasks).

Not yet implemented: approve / reject / modify (next phase), tasks from approved plans,
replanning. The mobile app's plan, task and notification screens still use its local mock API.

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

Authentication tests **mock Firebase** (`tests/auth_helpers.FakeTokenVerifier`): they test how
the API handles verified, invalid and expired tokens, not real Firebase tokens. Checking a real
token needs a Firebase project and a signed-in user; see "Authentication and access control".

Without a reachable server they are skipped and listed as **NOT EXECUTED** in the summary, so
`pytest` still runs on machines without Docker. To run only them, and fail instead of skipping:

```bash
docker compose up -d
pytest -v -m integration --require-db
```

Use `ruff format .` and `ruff check . --fix` to fix formatting and auto-fixable lint issues.
