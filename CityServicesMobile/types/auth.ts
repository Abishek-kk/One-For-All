import type { Technician } from './technician';

export interface LoginCredentials {
  employeeId: string;
  password: string;
  rememberMe: boolean;
}

export interface Session {
  technician: Technician;
  rememberMe: boolean;
  /** ISO 8601. */
  signedInAt: string;
}

export type LoginResult = { ok: true; technician: Technician } | { ok: false; message: string };
