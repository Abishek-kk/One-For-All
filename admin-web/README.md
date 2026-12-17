# Urban ATC — Administration Console (web)

Web console for **department** and **central administrators**. It uses the same Urban ATC FastAPI
server ([`../backend`](../backend)) and the same Firebase sign-in as the mobile app
([`../CityServicesMobile`](../CityServicesMobile)). It has no authentication system of its own.

**Phase 1:** sign-in, the app layout with its navigation, and the operations dashboard.

**Phase 2:** all records, incident and planned-work details, the central AI agent's impact analysis,
AI priority management, AI recommendation (action plan) review, cross-department coordination, task
management, the infrastructure map and audit history. Every page shows what the server stored; the
console never computes or fills in an AI result. Where the server has no endpoint for a feature
(plan decisions, tasks, the audit log), the page names the missing endpoint instead of pretending
the feature works. See [Not yet on the server](#not-yet-on-the-server).

## Stack

React 19 · TypeScript · Vite · Tailwind CSS v4 · TanStack Query · React Router · react-hook-form + zod · lucide-react · Leaflet (maps)

## Run locally

```bash
cd admin-web
npm install
cp .env.example .env.local   # then set VITE_FIREBASE_API_KEY
npm run dev                  # http://localhost:5173
```

1. Start the backend first (see `../backend/README.md`) on `http://127.0.0.1:8000`, with
   `FIREBASE_PROJECT_ID` set. In development, Vite proxies `/api` to the backend
   (`VITE_API_PROXY_TARGET`), so you don't need to change the backend's CORS settings.
2. Set `VITE_FIREBASE_API_KEY` to the Firebase Web API key. This is the same value as the mobile
   app's `EXPO_PUBLIC_FIREBASE_API_KEY`.
3. Sign in with the work email of a provisioned `DEPARTMENT_ADMIN` or `CENTRAL_ADMIN` account.
   Field-worker accounts are turned away and pointed to the mobile app.

**Without a server:** leave `VITE_FIREBASE_API_KEY` empty and choose **Open demo preview**. The
demo uses invented sample data (`src/demo/`) for the dashboard only. A banner on every page says
so, and a demo session never calls the server. The Phase 2 pages say they need the server in a
demo session: they show stored AI analyses and decisions, which are never invented.

`npm run build` type-checks and builds to `dist/`; `npm run lint` runs oxlint.

## Deploy

The build is a static single-page app.

1. Set the build-time variables (see `.env.example`), then `npm ci && npm run build`:
   - `VITE_FIREBASE_API_KEY`: the Firebase Web API key.
   - `VITE_API_URL`: the API's origin (e.g. `https://api.example.gov`) when the console is served
     from a different origin. Add the console's origin to the backend's `CORS_ORIGINS`. Leave it
     empty when a reverse proxy serves the console and forwards `/api` to the backend on the same
     origin (no CORS change needed).
   - `VITE_MAP_TILE_URL` / `VITE_MAP_ATTRIBUTION`: your map tile service. OpenStreetMap's public
     tiles (the default) are for light development use only.
2. Serve `dist/` from any static host (nginx, a CDN, object storage). **Rewrite unknown paths to
   `/index.html`** so deep links such as `/records/incidents/<id>` load the app. For nginx:
   `location / { try_files $uri /index.html; }`.
3. Serve it over HTTPS. Firebase tokens are kept in `sessionStorage` for the tab's lifetime.

`npm run preview` serves the built `dist/` locally to check a build.

## How sign-in works

1. The console sends the email and password to Firebase Auth over its REST API, the same way the
   mobile app does (`src/api/firebaseAuth.ts`).
2. It then calls `GET /users/me` and `GET /auth/permissions` with the Firebase ID token. Role,
   department, scope and permissions always come from the server.
3. The tokens are kept in `sessionStorage`, so the session survives a reload but ends when the tab
   closes. The token is refreshed before it expires, and a request that fails with
   `401 token_expired` is retried once.
4. If the server can't be reached when a session is restored, the session is kept and the console
   offers a retry instead of signing you out.

## Server endpoints used

| Endpoint | Used for |
| --- | --- |
| `GET /users/me`, `GET /auth/permissions` | Sign-in, profile, role-based navigation |
| `GET /health/ready` | Server / database status in the top bar |
| `GET /urban-state/overview` | Dashboard cards and charts; department IDs for planned-work filters |
| `GET /incidents`, `GET /incidents/{id}`, `PATCH /incidents/{id}/status` | Dashboard lists, incident details, status changes |
| `GET /decision-agent/incidents?lifecycle=ALL` | All Records (incidents with their analysis state and latest decision) |
| `GET /planned-works`, `GET /planned-works/{id}`, `PATCH /planned-works/{id}/status` | All Records (planned work), planned-work details |
| `GET /intelligence/incidents/{id}/analysis`, `POST …/analyze`, `GET …/analyses` | AI impact analysis (polls while a new incident's analysis runs), re-runs, history |
| `POST /intelligence/analyses/{id}/review` | Accept, correct or reject the AI classification |
| `POST /decision-agent/incidents/{id}/decide`, `GET …/decisions`, `GET /decision-agent/decisions/{id}` | Central agent decision for an incident |
| `POST /decision-agent/planned-works/{id}/analyze`, `GET …/decisions` | Planned-work preflight check |
| `GET /decision-agent/prioritisations/latest`, `POST /decision-agent/prioritisations` | AI Priority Management ranking, AI priority column in All Records |
| `GET /decision-agent/incidents/{id}/priority-explanation` (`include_ai`), `GET …/priority-history` | Why an incident has its priority; priority history |
| `POST /decision-agent/incidents/{id}/priority-override`, `POST …/priority-override/clear` | Priority override and removal (mandatory reason) |
| `GET /decision-agent/emergencies`, `POST /decision-agent/escalations/{id}/acknowledge` | Emergency escalations, always shown above the ranking |
| `GET/POST /decision-agent/incidents/{id}/cross-department-impacts`, `GET /decision-agent/cross-department-impacts` | Affected departments, critical facilities, dependencies vs. proximity; coordination page |
| `POST /action-plans/generate`, `GET /action-plans`, `GET /action-plans/{id}`, `GET /action-plans/{id}/history` | AI Recommendations, plan review, version and approval history, approved plans on Task Management |
| `GET /planned-work-conflicts`, `POST …/detect`, `POST …/{id}/acknowledge`, `…/resolve`, `…/dismiss`, `…/reopen` | Planned-work conflicts on the coordination page |
| `GET /gis/infrastructure`, `GET /gis/incidents`, `GET /gis/nearby-assets`, `GET /gis/nearby-places` | Infrastructure Map and the maps on record pages |
| `GET /urban-state/entities?entity_type=PLANNED_WORK&active_only=true` | Ongoing planned work on the Infrastructure Map |

Every decision is sent only after a confirmation dialog, and every list refreshes from the server
afterwards, so the page shows what the server recorded.

## Not yet on the server

The console says these are missing instead of showing invented data:

- **Plan decisions:** no endpoint to approve, reject or modify an action plan (`POST
  /action-plans/{id}/approve`, `/reject`, `/modify`), although plans are stored awaiting approval
  with their versions and approval records. The Accept / Reject / Modify buttons stay disabled.
- **Tasks:** no endpoints to list, create, assign, reassign or read tasks and their progress
  updates and photos, although the `tasks` table exists. Task Management lists approved plans'
  executable actions with assignment disabled. The mobile app also keeps tasks on the device.
- **Audit logs:** no endpoint to read them, although the table is written to. The Audit Logs page
  assembles each incident's history from the per-record histories the server offers (analyses,
  reviews, decisions, priority changes, overrides, escalations, plan versions, approvals). Status
  changes, task assignments, progress updates and completions are only in the audit log.
- **Users:** no endpoint to look up another user, so reporting workers and reviewers are shown by
  user ID, and there is no list of field workers to assign.
- **Search:** `/incidents` and `/planned-works` have no text search, incident-type filter or (for
  planned work) date filter. All Records applies those to the page shown and says so.
- **Photos:** evidence is stored as a reference (upload is a later server phase). Only `http(s)`
  links are shown as images; other references are labelled as not viewable.
- **Notifications:** no endpoint to read them, although the table exists. Affects the bell menu.
- **Sign-in by employee ID:** Firebase signs in by email, and no endpoint maps an employee ID to an
  email. The form recognises an employee ID and asks for the work email instead.

## Structure

```
src/
  api/          HTTP client, Firebase REST auth, endpoint functions (endpoints.ts),
                server response types (types.ts; aiTypes.ts for the central agent's results)
  auth/         Session state, admin-only access check, route guard
  data/         dashboard.ts (Phase 1, with demo data) and live.ts (Phase 2 queries and
                server actions; live sessions only)
  demo/         Labelled demo data, only used in demo sessions
  components/   layout/, dashboard/, charts/, ui/ (dialogs, notices, pagination),
                ai/ (analysis visuals), incident/, priority/, records/, map/ (Leaflet)
  lib/          Formatting, labels and tones, form helpers, the list of missing endpoints
  pages/        Login, Dashboard, Records, record details, AI priority, AI recommendations,
                plan details, coordination, tasks, map, audit logs, Settings placeholder, 404
  navigation.ts Sidebar items and the permission each needs
```
