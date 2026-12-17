/**
 * Connection settings, from Vite env variables (see .env.example). All are public client
 * configuration, never secrets.
 */
const env = import.meta.env;

const trimmed = (value: string | undefined) => value?.trim() || null;

export const config = {
  /** Empty: same origin (the Vite dev proxy forwards /api to the FastAPI server). */
  apiBaseUrl: (trimmed(env.VITE_API_URL) ?? '').replace(/\/+$/, ''),
  apiPrefix: '/api/v1',
  firebaseApiKey: trimmed(env.VITE_FIREBASE_API_KEY),
  firebaseEmulatorHost: trimmed(env.VITE_FIREBASE_AUTH_EMULATOR_HOST),
  demoEnabled: env.VITE_ENABLE_DEMO === 'true',
  /** Base map tiles. OpenStreetMap's public tiles suit development only; set your own tile
   * service for production (https://operations.osmfoundation.org/policies/tiles/). */
  mapTileUrl: trimmed(env.VITE_MAP_TILE_URL) ?? 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
  mapAttribution: trimmed(env.VITE_MAP_ATTRIBUTION) ?? '&copy; OpenStreetMap contributors',
} as const;

/** Sign-in against the Urban ATC server is possible. */
export const isServerConfigured = config.firebaseApiKey !== null;

/** The demo preview is offered when the server is not configured, or when enabled. */
export const isDemoAvailable = !isServerConfigured || config.demoEnabled;
