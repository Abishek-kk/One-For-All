import { ApiError } from '@/api/apiError';
import { serverApi } from '@/api/endpoints';
import type { PermissionsResponse, UserProfile } from '@/api/types';

import type { AdminUser } from './types';

export const ADMIN_ROLES = new Set(['DEPARTMENT_ADMIN', 'CENTRAL_ADMIN']);

export class AccessDeniedError extends Error {}

export function toAdminUser(profile: UserProfile, permissions: PermissionsResponse): AdminUser {
  return {
    id: profile.id,
    fullName: profile.full_name,
    email: profile.email,
    employeeId: profile.employee_id,
    role: profile.role.code,
    roleName: profile.role.name,
    department: profile.department,
    scope: permissions.scope,
    permissions: permissions.permissions,
  };
}

/**
 * The account behind a server-issued access token, loaded from the server. Role, department and
 * permissions come only from the server; field workers are turned away (they use the app).
 */
export async function loadAdminUser(token?: string): Promise<AdminUser> {
  const [profile, permissions] = await Promise.all([serverApi.profile(token), serverApi.permissions(token)]);
  if (profile.account_status !== 'ACTIVE') {
    throw new AccessDeniedError('This account is deactivated. Contact the central administrator.');
  }
  if (!ADMIN_ROLES.has(profile.role.code)) {
    throw new AccessDeniedError(
      'This console is for department and central administrators. Field staff use the Urban ATC mobile app.',
    );
  }
  return toAdminUser(profile, permissions);
}

/** Server answers that mean "you may not use the console", worded for the sign-in page. */
export function accessMessage(error: unknown): string | null {
  if (error instanceof AccessDeniedError) return error.message;
  if (error instanceof ApiError && (error.code === 'forbidden' || error.code === 'unauthorized')) {
    return error.message;
  }
  return null;
}
