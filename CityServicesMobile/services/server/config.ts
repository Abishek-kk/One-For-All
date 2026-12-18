/**
 * Connection to the Urban ATC FastAPI server (backend/). Set it, for example in
 * CityServicesMobile/.env.local (git-ignored), then restart Expo:
 *
 *   EXPO_PUBLIC_API_URL=http://192.168.1.20:8000
 *
 * With it set, sign-in (the server's own accounts), incident reports and AI analysis use the
 * server. Without it the app runs on its on-device demo data and AI analysis is shown as
 * unavailable: nothing is invented. Public client configuration, not a secret.
 */
const apiUrl = process.env.EXPO_PUBLIC_API_URL?.trim().replace(/\/+$/, '') || null;

export const serverConfig = { apiUrl } as const;

/** True when the app talks to the Urban ATC server instead of on-device demo data. */
export const isServerConfigured = apiUrl !== null;

export const API_PREFIX = '/api/v1';
