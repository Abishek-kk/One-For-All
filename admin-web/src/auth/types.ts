import type { AccessScope, DepartmentRef, Permission, RoleCode } from '@/api/types';

/** Who is signed in to the console, as the server records them. */
export interface AdminUser {
  id: string;
  fullName: string;
  email: string;
  employeeId: string;
  role: RoleCode;
  roleName: string;
  department: DepartmentRef | null;
  scope: AccessScope;
  permissions: readonly Permission[];
}

/** `live`: data from the Urban ATC server. `demo`: the labelled offline preview. */
export type SessionMode = 'live' | 'demo';

export type AuthState =
  | { status: 'restoring' }
  /** A stored session could not be checked because the server is unreachable: kept, retryable. */
  | { status: 'unavailable'; message: string }
  /** explicit: the administrator signed out, so the next sign-in starts at the dashboard. */
  | { status: 'signed_out'; notice?: string; explicit?: boolean }
  | { status: 'signed_in'; mode: SessionMode; user: AdminUser };

export type SignInResult = { ok: true } | { ok: false; message: string };
