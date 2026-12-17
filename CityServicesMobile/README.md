# Urban ATC — Technician Mobile App

Field app for onsite technicians in Water Management, Roads & Traffic, Electricity and
Waste Management. Built with Expo (SDK 58), TypeScript, Expo Router, React Hook Form + Zod,
Zustand and TanStack Query.

> **Demo data, with an optional server connection.** By default all data comes from a local
> mock service and is labelled as sample data. Without the Urban ATC server, AI analysis is a
> prototype simulation computed on the phone and marked "PROTOTYPE SIMULATION" wherever it is
> shown (see below). Connect the server for real sign-in, incident reports and Gemini analysis.

## Getting started

```bash
npm install
npm start          # starts the Expo dev server; scan the QR code with Expo Go
npm run android    # opens on a connected Android device or emulator
npm run ios        # opens on the iOS simulator (macOS only)
```

### Sample accounts

Any password of 6 or more characters works for these Employee IDs:

| Employee ID | Name                | Department       |
| ----------- | ------------------- | ---------------- |
| WM-10482    | Abishek Kumar       | Water Management |
| RT-20517    | Meena Rajan         | Roads & Traffic  |
| EL-30244    | Karthik Subramanian | Electricity      |
| SW-40391    | Priya Natarajan     | Waste Management |

Sample data is stored on the device and can be restored from **Profile → Reset Sample Data**.

## Scripts

| Script              | Purpose                                   |
| ------------------- | ----------------------------------------- |
| `npm start`         | Start the Expo dev server                 |
| `npm run typecheck` | Type-check the project with `tsc`         |
| `npm run lint`      | Lint with ESLint (Expo config + Prettier) |
| `npm run format`    | Format all files with Prettier            |

## Project structure

```
app/                     Expo Router routes
  (auth)/login.tsx       Sign-in (only reachable when signed out)
  (tabs)/                Home, Report, My Tasks, Notifications, Profile
  incidents/new.tsx      Unexpected incident report (photos + verified GPS required)
  planned-work/new.tsx   Planned work report
  task-details/[id]/     Task details and the progress / obstacle / assistance / completion form
  verification/          Verification requests and response form
  action-plans/          Coordinated action plans (view and acknowledge only)
  incidents/[id].tsx     Incident details with its AI Impact Analysis
  analysis/[id].tsx      Full Urban ATC AI analysis of an incident (server or simulation)
  notification-details/  Notification detail
  history/               Work history and submitted reports
components/              UI primitives (ui/), shared pieces (common/) and per-module components
constants/               Design tokens, categories, departments, option lists, translations
hooks/                   queries.ts (TanStack Query hooks) and form, photo and location hooks
services/
  api.ts                 UrbanAtcApi interface; mock, or mock + server when configured
  mock/                  Mock implementation, sample seed data, local persistence and the
                         prototype AI simulation (simulatedIntelligence.ts)
  server/                Urban ATC server: config, Firebase REST sign-in, authenticated client
store/                   authStore (session) and appStore (language, notification settings)
types/                   Domain types
utils/                   Zod schemas, validation, date and link helpers
```

## Prototype AI simulation (no server)

Without the server, `services/mock/simulatedIntelligence.ts` produces the AI analysis on the
phone so the screens can be demonstrated. It applies Urban ATC's rules (category to department,
the cascade rules, risk points and thresholds) to the report's text, severity and situation. The
"AI understanding" is a template built from the category and title: it is not Gemini output, and
no infrastructure data is read. Nearby assets are simulated, so every impact is UNVERIFIED or
UNKNOWN and confidence is LOW (INSUFFICIENT_DATA without GPS). A new report is "analysing" for
about 6 seconds, then the result appears. Every screen that shows it carries a
"PROTOTYPE SIMULATION" notice.

Where to see it: Home → "Urban ATC AI Intelligence" (four sample incidents, one per department),
the confirmation after reporting an incident, and Report or History → an incident →
**View Full AI Analysis**. Simulated results are not scoped by technician: every sample account
sees all of them.

## Connecting the Urban ATC server (AI analysis)

Create `CityServicesMobile/.env.local` (git-ignored; see `.env.example`) and restart Expo:

```dotenv
EXPO_PUBLIC_API_URL=http://192.168.1.20:8000      # the FastAPI server, reachable from the phone
EXPO_PUBLIC_FIREBASE_API_KEY=<Firebase Web API key>  # same Firebase project as the server
```

With both set (`services/server/config.ts`):

- **Sign-in** uses the work email and password (Firebase Authentication REST API), then
  `GET /api/v1/users/me`. Only provisioned server accounts with a department can sign in. The ID
  token is refreshed before it expires and on `401 token_expired`; a session that can no longer
  be refreshed signs out. "Remember me" keeps the session and its tokens on the device.
- **Incident reports** go to `POST /api/v1/incidents`. The server analyses each one in the
  background. Photos stay on the device (the server has no photo upload yet).
- **AI analysis**: the dashboard section "Urban ATC AI Intelligence"
  (`GET /api/v1/intelligence/analyses/recent`), the submission confirmation and the incident
  details screen (`GET /api/v1/intelligence/incidents/{id}/analysis`, polled while `PENDING`),
  and the full analysis screen. Department admins get "Run analysis"
  (`POST /api/v1/intelligence/incidents/{id}/analyze`).
- Tasks, verification, action plans, notifications and history still use on-device data.

Screens never call the mock or the server directly. They use the hooks in `hooks/queries.ts`,
which call `api` from `services/api.ts`. Access rules in the mock (own tasks only,
department-scoped plans and verifications, redacted instructions for other departments) must
also be enforced by the server when those modules move to it.

## Conventions

- Import with the `@/` alias, e.g. `import { theme } from '@/theme'`.
- Components read colours, spacing and type from `theme`; avoid hard-coded values.
- Use the semantic colour roles in `constants/colors.ts` (`primary`, `textMuted`, `error`, ...),
  not the raw palette.
- UI strings that appear in navigation and key labels go through `useTranslation()`; add new
  keys to `en` in `constants/translations.ts` first, then TypeScript requires the Tamil entry.
