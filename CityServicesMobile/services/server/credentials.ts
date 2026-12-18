import type { ServerCredentials } from '@/types/auth';

type Listener = (credentials: ServerCredentials | null) => void;

let current: ServerCredentials | null = null;
const listeners = new Set<Listener>();

/**
 * The signed-in user's server-issued tokens, in memory. The API client reads and refreshes them;
 * the auth store fills them at sign-in, keeps a copy with a remembered session, and signs out
 * when they are cleared because the session can no longer be refreshed.
 */
export const serverCredentials = {
  get: (): ServerCredentials | null => current,
  set(next: ServerCredentials | null): void {
    current = next;
    listeners.forEach((listener) => listener(next));
  },
  subscribe(listener: Listener): () => void {
    listeners.add(listener);
    return () => {
      listeners.delete(listener);
    };
  },
};
