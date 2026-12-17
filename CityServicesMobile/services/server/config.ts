/**
 * Connection to the Urban ATC FastAPI server (backend/). Set both values, for example in
 * CityServicesMobile/.env.local (git-ignored), then restart Expo:
 *
 *   EXPO_PUBLIC_API_URL=http://192.168.1.20:8000
 *   EXPO_PUBLIC_FIREBASE_API_KEY=<Firebase project Web API key>
 *
 * With both set, sign-in, incident reports and AI analysis use the server. Without them the app
 * runs on its on-device demo data and AI analysis is shown as unavailable: nothing is invented.
 * Both values are public client configuration, not secrets.
 */
const apiUrl = process.env.EXPO_PUBLIC_API_URL?.trim().replace(/\/+$/, '') || null;
const firebaseApiKey = process.env.EXPO_PUBLIC_FIREBASE_API_KEY?.trim() || null;

export const serverConfig = { apiUrl, firebaseApiKey } as const;

/** True when the app talks to the Urban ATC server instead of on-device demo data. */
export const isServerConfigured = apiUrl !== null && firebaseApiKey !== null;

export const API_PREFIX = '/api/v1';
