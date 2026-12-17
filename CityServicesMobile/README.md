# Urban ATC — Technician Mobile App

Field app for onsite technicians in Water Management, Roads & Traffic, Electricity and
Waste Management. Built with Expo (SDK 58), TypeScript, Expo Router, React Hook Form + Zod,
Zustand and TanStack Query.

> **Frontend only, sample data.** There is no backend yet. All data comes from a local mock
> service and is labelled as sample data in the app. The impact analysis screen shows written
> sample content, not AI output.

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
  analysis/[id].tsx      Impact analysis (sample content)
  notification-details/  Notification detail
  history/               Work history and submitted reports
components/              UI primitives (ui/), shared pieces (common/) and per-module components
constants/               Design tokens, categories, departments, option lists, translations
hooks/                   queries.ts (TanStack Query hooks) and form, photo and location hooks
services/
  api.ts                 UrbanAtcApi interface: the contract a real backend will implement
  mock/                  Mock implementation, sample seed data and local persistence
store/                   authStore (session) and appStore (language, notification settings)
types/                   Domain types
utils/                   Zod schemas, validation, date and link helpers
```

## Connecting a backend later

Screens never call the mock directly. They use the hooks in `hooks/queries.ts`, which call
`api` from `services/api.ts`. To connect Firebase / FastAPI, implement `UrbanAtcApi` and
point the `api` export at it. Access rules in the mock (own tasks only,
department-scoped plans and verifications, redacted instructions for other departments) must
also be enforced by the server.

## Conventions

- Import with the `@/` alias, e.g. `import { theme } from '@/theme'`.
- Components read colours, spacing and type from `theme`; avoid hard-coded values.
- Use the semantic colour roles in `constants/colors.ts` (`primary`, `textMuted`, `error`, ...),
  not the raw palette.
- UI strings that appear in navigation and key labels go through `useTranslation()`; add new
  keys to `en` in `constants/translations.ts` first, then TypeScript requires the Tamil entry.
