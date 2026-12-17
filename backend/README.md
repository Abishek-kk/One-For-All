# Urban ATC — Backend

Backend API for **Urban ATC — Adaptive Urban Coordination Controller**, which coordinates field
work across four city departments: Water Management, Roads & Traffic, Electricity and Waste
Management. The mobile technician app lives in [`../CityServicesMobile`](../CityServicesMobile).

> **Phase 01 — foundation only.** This version provides the application skeleton, configuration,
> logging, error handling, health checks and tests. There is no database connection,
> authentication or business API yet; those arrive in later phases.

## Technology stack

| Area                | Tools                                                    |
| ------------------- | -------------------------------------------------------- |
| Language            | Python 3.12+                                             |
| Web framework       | FastAPI, served by Uvicorn                               |
| Validation & config | Pydantic v2, pydantic-settings, python-dotenv            |
| Database foundation | SQLAlchemy 2.x, Alembic (configured, not connected)      |
| Firebase foundation | Firebase Admin SDK (installed, not initialised)          |
| Quality             | Pytest, HTTPX (test client), Ruff (lint and format)      |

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
repositories/ Data access (PostgreSQL/PostGIS, Firestore). Services never query directly.
   │
   ▼
models/       SQLAlchemy models (database tables).

core/         Cross-cutting: settings, logging, exception handling.
schemas/      Pydantic request and response models shared by routes and services.
```

Every error response has the same shape, and internal details are never returned to the client:

```json
{ "error": { "code": "not_found", "message": "Not Found" } }
```

Logs are human-readable text when `ENVIRONMENT=development` and JSON lines in every other
environment, ready for a log collector.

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
│   │           └── health.py    GET /api/v1/health
│   ├── core/
│   │   ├── config.py            Settings from environment variables and .env
│   │   ├── logging.py           Text / JSON log formatting
│   │   └── exceptions.py        AppError classes and JSON error handlers
│   ├── schemas/common.py        Root, health and error response models
│   ├── services/system_service.py
│   ├── models/base.py           SQLAlchemy declarative base (no tables yet)
│   ├── repositories/            Empty until the database phase
│   └── utils/
├── alembic/                     Migration environment (reads DATABASE_URL from settings)
├── tests/
├── .env.example
├── alembic.ini
├── pyproject.toml               Project metadata, Ruff and Pytest configuration
└── requirements.txt
```

## Setup

All commands run from the `backend/` directory.

### 1. Create and activate a virtual environment

Windows (PowerShell):

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

If PowerShell blocks the script, run
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, or use `.venv\Scripts\activate.bat`
from Command Prompt.

Linux / macOS:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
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

The app runs with safe development defaults even without a `.env` file. Never commit `.env`.

| Variable              | Default                       | Notes                                                      |
| --------------------- | ----------------------------- | ---------------------------------------------------------- |
| `APP_NAME`            | `Urban ATC API`               |                                                            |
| `APP_VERSION`         | `1.0.0`                       |                                                            |
| `ENVIRONMENT`         | `development`                 | `development`, `test`, `staging` or `production`           |
| `DEBUG`               | `false`                       | Must be `false` in staging and production                  |
| `API_V1_PREFIX`       | `/api/v1`                     |                                                            |
| `SECRET_KEY`          | development placeholder       | **Required** in staging and production; startup fails otherwise |
| `BACKEND_HOST`        | `127.0.0.1`                   | For your own launch scripts; pass `--host` to Uvicorn      |
| `BACKEND_PORT`        | `8000`                        | For your own launch scripts; pass `--port` to Uvicorn      |
| `CORS_ORIGINS`        | empty (CORS off)              | Comma-separated origins; `*` is rejected when deployed     |
| `DATABASE_URL`        | empty                         | Not used until the database phase                          |
| `FIREBASE_PROJECT_ID` | empty                         | Not used until the Firebase phase                          |
| `LOG_LEVEL`           | `INFO`                        | `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`            |

Generate a secret key with:

```bash
python -c "import secrets; print(secrets.token_urlsafe(64))"
```

## Run the server

```bash
uvicorn app.main:app --reload
```

To reach the API from a phone on the same Wi-Fi (for the mobile app), listen on all interfaces:

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### URLs

| URL                                    | What                       |
| -------------------------------------- | -------------------------- |
| http://127.0.0.1:8000                  | API information            |
| http://127.0.0.1:8000/api/v1/health    | Health check               |
| http://127.0.0.1:8000/docs             | Swagger UI                 |
| http://127.0.0.1:8000/redoc            | ReDoc                      |
| http://127.0.0.1:8000/openapi.json     | OpenAPI schema             |

## Tests and code quality

```bash
pytest -v
ruff check .
ruff format --check .
```

Use `ruff format .` and `ruff check . --fix` to fix formatting and auto-fixable lint issues.

## Database migrations

Alembic is configured but there are no migrations yet. It reads `DATABASE_URL` from the
settings, so the URL never goes in `alembic.ini`. From the database phase onward:

```bash
alembic revision --autogenerate -m "describe the change"
alembic upgrade head
```

New model modules must be imported in `app/models/__init__.py` so autogenerate can see them.
