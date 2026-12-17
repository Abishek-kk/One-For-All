# Administrator website backend: inspection report and phase log

Scope: what the FastAPI backend already gives the administrator website (`admin-web/`), what
it lacks, and how each of the 12 phases fills the gap without a second database, a second
authentication system, or new AI agents.

Inspected at commit `ddb1fdc` (2026-12-18). Baseline: 826 unit tests pass; the 126 integration
tests are skipped because no PostgreSQL + PostGIS server is reachable on this machine (Docker
is not installed; the local `postgresql-x64-18` service is stopped and has no PostGIS check).

## 1. What already exists and works

| Area | Where | Notes |
| --- | --- | --- |
| Database | PostgreSQL 16 + PostGIS 3.4, 13 Alembic revisions | 25 models. Audit log is append-only via trigger. Every FK is `ON DELETE RESTRICT`. |
| Auth | `app/auth/` (Firebase Admin ID-token verification), `app/core/security.py` | Roles FIELD_WORKER, DEPARTMENT_ADMIN, CENTRAL_ADMIN; permission matrix; `scope_filter` / `ensure_record_access` for department isolation. Role always read from PostgreSQL. |
| Incidents, planned work | `/incidents`, `/planned-works` | Submit (mobile), list with filters, status transitions (audited). |
| AI: 5 specialised agents + central agent | `app/intelligence/` (`decision_agent.py` = `UrbanATCDecisionAgent`), Gemini in `gemini.py` / `decision_explainer.py` | Rule-based core; Gemini only interprets and explains, with fallbacks. Built once in `create_app`. **Reused, not duplicated.** |
| Impact analysis | `/intelligence/incidents/{id}/analyze`, `/analysis`, `/analyses`; `/intelligence/analyses/{id}/review` | Stored in `incident_analyses`, with history. |
| Prioritisation | `/decision-agent/prioritisations` (+ `/latest`), `…/priority-explanation`, `…/priority-history`, `…/priority-override` (+ `/clear`) | Weighted, configurable (`PRIORITY_WEIGHTS`), with override reason and history. |
| Emergency escalation | `/decision-agent/emergencies`, `/decision-agent/escalations/{id}/acknowledge` | Notifies administrators. |
| Cross-department impacts | `/decision-agent/incidents/{id}/cross-department-impacts`, `/decision-agent/cross-department-impacts` | Separates verified dependency, spatial proximity, possible impact, unknown. |
| Action plans | `/action-plans/generate`, `/action-plans`, `/action-plans/{id}`, `/action-plans/{id}/history` | Plans start `PENDING_APPROVAL`; versions in `action_plan_versions`; `approvals` rows created PENDING. DB refuses an approved status without approver. |
| Planned-work conflicts | `/planned-work-conflicts` (+ `/detect`, `/{id}`, `/acknowledge`, `/resolve`, `/dismiss`, `/reopen`) | Confirmed vs potential certainty, events history. |
| GIS | `/gis/infrastructure`, `/gis/nearby-assets`, `/gis/nearby-places`, `/gis/incidents` | GeoJSON, bbox, reliability labels (VERIFIED / UNVERIFIED / SIMULATED / OUTDATED / UNKNOWN). |
| Urban state | `/urban-state/overview`, `/urban-state/entities`, graph routes | Counts and department summaries. |
| Health | `/api/v1/health`, `/api/v1/health/ready` | |

Tables available: departments, roles, users, infrastructure_assets, places, incidents,
planned_works, verifications, incident_analyses, agent_decisions, priority_runs,
incident_priorities, priority_changes, priority_overrides, escalation_events,
impact_coordinations, impact_findings, planned_work_conflicts, work_conflict_events,
action_plans, action_plan_versions, approvals, tasks, task_progress_updates, evidence,
audit_logs, notifications.

## 2. What is missing (the work)

The schema already models almost everything the website needs; what is missing is mostly
**endpoints and services** over existing tables.

| Gap | Table exists? | Phase |
| --- | --- | --- |
| Admin-only auth handshake, admin role names, logout, admin profile | users | 1 (**done**) |
| Dashboard aggregates (statistics, department overview, recent activity, pending approvals) in one place, with date/department filters | yes | 2 |
| Unified records list (incidents + planned work), record summary, CSV export, text search, worker / location filters | yes | 3 |
| User lookup (reporting worker names, field workers to assign) | users | 3 / 8 |
| **Plan decisions: accept / reject / modify** | approvals, action_plan_versions | 6 |
| **Tasks: create from approved plan, assign, reassign, progress, history, overview** | tasks, task_progress_updates, evidence | 8 |
| **Worker task endpoints for the mobile app** (today the app keeps tasks on the device) | same | 8 |
| Completion verification | tasks + verifications | 8 |
| Adaptive replanning (`PlanChangeType.REVISED` exists, no code uses it) | action_plan_versions | 10 |
| **Notifications read API** (rows are written, never readable) | notifications | 10 |
| **Audit log read API** | audit_logs | 11 |
| Evidence upload (only references are stored) | evidence | 12 (secure upload) |
| `GET /health` at the root (only `/api/v1/health` exists), deployment docs, Dockerfile | n/a | 12 |

## 3. Route map: `/api/v1/admin/*` versus existing routes

The spec asks for every admin route under `/api/v1/admin`, and also says not to duplicate
endpoints. Rule applied: **new functionality lives under `/admin`**; where an existing route
already does the job, the admin route is a thin delegate to the *same service function*
(no copied logic, one database, one agent), or the existing route is documented here instead.
The final decision per route is recorded when its phase lands.

| Spec route | Existing equivalent | Plan |
| --- | --- | --- |
| `POST /admin/auth/verify`, `GET /admin/auth/me`, `POST /admin/auth/logout`, `GET /admin/profile` | `/auth/me`, `/auth/permissions`, `/users/me` (any role) | New (admin-only check, admin role names, token expiry, audited sign-out). Done. |
| `/admin/dashboard/*` | `/urban-state/overview` (partial) | New aggregates; reuse urban-state counting. |
| `/admin/records*` | `/decision-agent/incidents`, `/planned-works` | New unified view. |
| `/admin/intelligence/{id}/analyze`, `/analysis`, `/history` | `/intelligence/incidents/{id}/…` | Delegate to `intelligence.service`. |
| `/admin/priorities*` | `/decision-agent/prioritisations*`, `…/priority-*` | Delegate; `recalculate` runs the central agent. |
| `/admin/action-plans*` | `/action-plans*` | Delegate; `generate` uses the central agent. |
| `/admin/approvals*` | none | New (Phase 6). |
| `/admin/coordination*` | `/decision-agent/…/cross-department-impacts` | Delegate + new update/notify. |
| `/admin/work-conflicts*` | `/planned-work-conflicts*` | Delegate + `PATCH …/status` mapping onto existing transitions. |
| `/admin/tasks*` | none | New (Phase 8). |
| `/admin/map/*` | `/gis/*` | Delegate + combined overview. |
| `/admin/replanning/*` | none | New (Phase 10), through the central agent. |
| `/admin/notifications*` | none | New (Phase 10). |
| `/admin/audit-logs*` | none | New (Phase 11). |

## 4. Integration notes and decisions

- **Department codes.** The spec says WATER, ROADS, ELECTRICITY, WASTE. The database and the
  mobile app use `WATER`, `ROADS_TRAFFIC`, `ELECTRICITY`, `WASTE_MANAGEMENT`. These are kept
  (renaming would break the mobile contract and the CHECK constraints).
- **Roles.** "Department Administrator" = `DEPARTMENT_ADMIN`; "System Administrator" =
  `CENTRAL_ADMIN`. Admin responses carry both the stored role and `admin_role`
  (`DEPARTMENT_ADMINISTRATOR` / `SYSTEM_ADMINISTRATOR`).
- **Logout with Firebase.** ID tokens are stateless; the server cannot end one. Logout is
  audited, and with `revoke_all_sessions` the refresh tokens are revoked (all devices, needs the
  service account; issued ID tokens are rejected at once only with `FIREBASE_CHECK_REVOKED=true`).
- **Integration tests** need PostgreSQL + PostGIS. Until one is available, DB-backed behaviour
  in new phases is covered by unit tests with faked sessions plus integration tests that are
  written but reported NOT EXECUTED. No phase is reported as verified against a real database
  until it has been.

## 5. Phase log

### Phase 1: Admin authentication and access control — done

Added:
- `POST /api/v1/admin/auth/verify`, `GET /api/v1/admin/auth/me`, `POST /api/v1/admin/auth/logout`,
  `GET /api/v1/admin/profile` (`app/api/v1/endpoints/admin/`).
- `ensure_admin`, `ensure_system_admin`, `admin_department_filter`, `AdminRole`
  (`app/core/security.py`); `AdminUser`, `SystemAdminUser`, `require_admin_permissions`
  dependencies (`app/auth/dependencies.py`) for every later admin route.
- `VerifiedToken.expires_at` and `FirebaseTokenVerifier.revoke_sessions`.
- Sign-out audit (`ADMIN_SIGNED_OUT`) in `app/services/admin_auth_service.py`.

Errors: `401 not_authenticated | invalid_token | token_expired | token_revoked`,
`403 admin_access_required | account_inactive | account_not_provisioned |
admin_department_missing | department_out_of_scope | system_admin_required`,
`503 authentication_not_configured | session_revocation_unavailable`.

Tests: `tests/test_admin_auth.py` (28) and 2 verifier tests in `tests/test_auth.py`. Firebase
and the database session are mocked. Not verified against real Firebase or PostgreSQL.
No migration needed.
