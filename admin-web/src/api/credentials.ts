import type { Credentials } from './serverAuth';

type Listener = (credentials: Credentials | null) => void;

/**
 * The signed-in administrator's server-issued tokens. Kept in sessionStorage, so a session survives a
 * page reload but ends when the browser tab closes (an operations console is often shared).
 */
const STORAGE_KEY = 'urban-atc-admin.credentials';
const listeners = new Set<Listener>();

function load(): Credentials | null {
  try {
    const raw = sessionStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    const value = JSON.parse(raw) as Partial<Credentials>;
    if (typeof value.idToken === 'string' && typeof value.refreshToken === 'string' && typeof value.expiresAt === 'number') {
      return value as Credentials;
    }
  } catch {
    // Corrupt entry: treated as signed out.
  }
  return null;
}

let current: Credentials | null = load();

export const credentialStore = {
  get: (): Credentials | null => current,
  set(next: Credentials | null): void {
    current = next;
    if (next) sessionStorage.setItem(STORAGE_KEY, JSON.stringify(next));
    else sessionStorage.removeItem(STORAGE_KEY);
    listeners.forEach((listener) => listener(next));
  },
  subscribe(listener: Listener): () => void {
    listeners.add(listener);
    return () => {
      listeners.delete(listener);
    };
  },
};
