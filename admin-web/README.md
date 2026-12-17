# Urban ATC — Administration Console (web)

Web console for **department** and **central administrators**. It uses the same Urban ATC FastAPI
server ([`../backend`](../backend)) and the same Firebase sign-in as the mobile app
([`../CityServicesMobile`](../CityServicesMobile)). It has no authentication system of its own.

**Phase 1:** sign-in, the app layout with its navigation, and the operations dashboard. The other
sections are placeholder pages. Each one lists the server endpoints that are ready for it and the
ones that are still missing.

## Stack

React 19 · TypeScript · Vite · Tailwind CSS v4 · TanStack Query · React Router · react-hook-form + zod · lucide-react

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
demo uses invented sample data (`src/demo/`). A banner on every page says so, and a demo session
never calls the server.

`npm run build` type-checks and builds to `dist/`. When the built console is served from a
different origin than the API, set `VITE_API_URL` and add the console's origin to the backend's
`CORS_ORIGINS`.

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
| `GET /urban-state/overview` | Summary cards, workload by stage, activity per department |
| `GET /incidents` (`lifecycle`, `severity`, `limit`) | Recent incidents, critical/high count, pending incident reports |
| `GET /planned-works?status=PENDING` / `UNDER_REVIEW` | Pending planned-work approvals |
| `GET /decision-agent/prioritisations/latest?level=CRITICAL&level=HIGH` | High-priority incidents. If no prioritisation has run yet (`404 not_prioritised`), the console lists unresolved incidents by reported severity instead |

## Not yet on the server

The console says these are missing instead of showing invented numbers:

- **Tasks:** no endpoints for the task list, assignment or progress updates, although the `tasks`
  table exists. Affects the *Completed tasks* card and *Recent task updates*.
- **Notifications:** no endpoint to read them, although the table exists. Affects the bell menu.
- **Audit logs:** no endpoint to read them, although the table is written to.
- **Sign-in by employee ID:** Firebase signs in by email, and no endpoint maps an employee ID to an
  email. The form recognises an employee ID and asks for the work email instead.

## Structure

```
src/
  api/          HTTP client, Firebase REST auth, endpoint functions, server response types
  auth/         Session state, admin-only access check, route guard
  data/         Dashboard queries (one per section; switches to demo data in demo sessions)
  demo/         Labelled demo data, only used in demo sessions
  components/   layout/ (sidebar, top bar), dashboard/, charts/, ui/
  pages/        Login, Dashboard, placeholder sections, 404
  navigation.ts Sidebar items, the permission each needs, and the server support for each
```
