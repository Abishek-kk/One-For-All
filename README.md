Name: GAURI Git Hub ID ---> Gauri-vig Name: ABISHEK.K Git Hub ID ---> Abishek-kk

# Urban ATC: Urban Air Traffic Control for City Services

Urban ATC coordinates a city's water, roads and traffic, electricity and waste departments the way air traffic control coordinates aircraft. Each department sees its own work. The central coordinator sees how one department's incident or planned work affects the others.

Field workers report problems from a mobile app. The backend checks each report against a map of the city's infrastructure, and AI agents analyse it and recommend a plan. Department and central administrators then review, approve and assign the work on a website, and workers carry it out and report progress from the app.

> **Prototype.** The city on the map, Navapura, is fictional and simulated. Its pipelines, cables and facilities are synthetic data, not verified real-world infrastructure.

## What's in this repository

| Folder | What it is | Built with |
|---|---|---|
| [`CityServicesMobile/`](CityServicesMobile/) | Mobile app for field workers: report incidents on the city map, see assigned tasks, post progress, obstacles and completion | Expo, React Native, TypeScript |
| [`admin-web/`](admin-web/) | Website for department and central administrators | React, Vite, TypeScript, Tailwind CSS |
| [`backend/`](backend/) | API server, database, sign-in and AI analysis | Python, FastAPI, SQLAlchemy, PostgreSQL + PostGIS |
| [`UrbanATC-CityBlueprint/`](UrbanATC-CityBlueprint/) | The simulated 2D city (GeoJSON) and a standalone map viewer | React, Leaflet, Turf.js |

The City Blueprint is the only operational map in both the mobile app and the website. Locations are picked on it, not taken from the phone's GPS.

## Features

**Mobile app (field workers)**
- Sign in with employee ID or email and password.
- Report an incident by picking its location on the city map; the server links it to the nearby infrastructure.
- See tasks assigned to you, start them, post progress, report an obstacle, ask for help, mark them complete.
- See the AI analysis of your own reports.

**Admin website (department and central administrators)**
- Dashboard and all records (incidents and planned work) within your department or, for the central admin, the whole city.
- AI analysis of each incident, AI priority ranking, and cross-department coordination.
- AI-recommended action plans: accept, reject (with a reason) or modify them. A plan involving more than one department needs the central administrator.
- Task management: assign each step of an approved plan to a field worker, then monitor progress, blockers and completion, and reassign when needed.
- Infrastructure map of the City Blueprint.
- Audit logs: who did what and when, with before and after values. Read-only.
- Settings: your profile and password, and for the central admin, user and department management.

**Backend**
- Sign-in with server-issued tokens; passwords stored only as scrypt hashes.
- Role and department are always read from the database. Field workers see only their own work, department admins only their department, the central admin everything.
- AI agents analyse incidents, estimate cross-department impact, prioritise, escalate and draft action plans. They only advise: a person approves every plan.
- Every change is written to an append-only audit log.

## Roles

| Role | Uses | Can see and do |
|---|---|---|
| Field worker | Mobile app | Report incidents, work on their own tasks |
| Department administrator | Website | Review, decide and assign work for their own department |
| Central administrator | Website | Everything city-wide, cross-department decisions, users and departments |

## Running it locally (Windows)

Requirements: Python 3.14, Node.js 22 or later, PostgreSQL 18 with PostGIS 3, and the Expo Go app on a phone for the mobile app.

1. Set up each part once, following its own README:
   - [`backend/README.md`](backend/README.md): Python environment, `.env`, database and migrations.
   - [`admin-web/README.md`](admin-web/README.md): `npm install` and `.env.local`.
   - [`CityServicesMobile/README.md`](CityServicesMobile/README.md): `npm install` and `.env.local`. Set `EXPO_PUBLIC_API_URL` to this PC's network address, for example `http://192.168.1.20:8000`.
2. Start everything from the repository folder:

   ```powershell
   .\start-dev.ps1
   ```

   This starts the database, the backend on port 8000, the website on port 5173 and the Expo server, each in its own window. Missing demo accounts are created on the first start.
3. Open http://localhost:5173 for the website. For the mobile app, connect the phone to the same Wi-Fi as the PC and scan the QR code in the Expo window with Expo Go.

`start-db.ps1` and `stop-db.ps1` start and stop only the database. They expect a portable PostgreSQL in `.localdb/`, which is not stored in the repository; the backend README also explains how to run the database with Docker instead.

API documentation is at http://localhost:8000/docs while the backend is running.

## Demo accounts

All demo accounts use the password `UrbanATC@2026`. Sign in with the employee ID or the email.

| Role | Employee ID | Email |
|---|---|---|
| Central administrator | CA-0001 | central.admin@urbanatc.demo |
| Water administrator | WM-ADMIN | water.admin@urbanatc.demo |
| Roads administrator | RT-ADMIN | roads.admin@urbanatc.demo |
| Electricity administrator | EL-ADMIN | power.admin@urbanatc.demo |
| Waste administrator | WS-ADMIN | waste.admin@urbanatc.demo |
| Water field worker | WM-1001 | water.worker@urbanatc.demo |
| Water field worker | WM-1002 | water.worker2@urbanatc.demo |
| Roads field worker | RT-1001 | roads.worker@urbanatc.demo |
| Electricity field worker | EL-1001 | power.worker@urbanatc.demo |
| Waste field worker | WS-1001 | waste.worker@urbanatc.demo |

These are for local demonstrations only. Change or remove them before running Urban ATC anywhere else.

## Try the full flow

1. On the phone, sign in as **WM-1001** and report a water leak on the map.
2. On the website, sign in as **WM-ADMIN**. Open the incident under All Records to see the AI analysis.
3. Under AI Recommendations, generate a plan for it and accept it.
4. Under Task Management, assign the plan's steps to WM-1001.
5. Back on the phone, open My Tasks, start the task, post progress and mark it complete.
6. On the website, watch the task progress, then see every step under Audit Logs.

## Tests

```powershell
cd backend;    .\.venv\Scripts\python -m pytest -q --ignore=tests/integration
cd admin-web;  npm run lint; npm run build
cd CityServicesMobile;  npx tsc --noEmit
```

The backend's `tests/integration` suite needs a running PostgreSQL with PostGIS.
