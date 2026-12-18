import type { Technician } from './technician';

export interface LoginCredentials {
  /** Employee ID in demo mode; the work email when connected to the Urban ATC server. */
  employeeId: string;
  password: string;
  rememberMe: boolean;
}

export type ServerRole = 'FIELD_WORKER' | 'DEPARTMENT_ADMIN' | 'CENTRAL_ADMIN';

/** Tokens issued by the Urban ATC server (POST /auth/login). */
export interface ServerCredentials {
  idToken: string;
  refreshToken: string;
  /** Epoch milliseconds when idToken expires. */
  expiresAt: number;
}

/** The server account behind a session, when the app is connected to the Urban ATC server. */
export interface ServerSession {
  userId: string;
  role: ServerRole;
  roleName: string;
  credentials: ServerCredentials;
}

export interface Session {
  technician: Technician;
  rememberMe: boolean;
  /** ISO 8601. */
  signedInAt: string;
  /** Null in demo mode (on-device data only). */
  server?: ServerSession | null;
}

export type LoginResult =
  { ok: true; technician: Technician; server?: ServerSession } | { ok: false; message: string };
