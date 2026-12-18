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
  demoEnabled: env.VITE_ENABLE_DEMO === 'true',
} as const;

/** Sign-in against the Urban ATC server (its own accounts; in development via the Vite proxy). */
export const isServerConfigured = true;

/** The demo preview (invented, labelled sample data) is offered when enabled. */
export const isDemoAvailable = config.demoEnabled;
