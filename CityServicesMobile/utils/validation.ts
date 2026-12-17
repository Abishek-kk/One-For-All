import type { LoginFieldErrors } from '@/types/auth';

export function validateLoginForm(employeeId: string, password: string): LoginFieldErrors {
  const errors: LoginFieldErrors = {};

  if (employeeId.trim().length === 0) {
    errors.employeeId = 'Enter your Employee ID.';
  }
  if (password.length === 0) {
    errors.password = 'Enter your password.';
  }

  return errors;
}

export const hasErrors = (errors: LoginFieldErrors): boolean => Object.keys(errors).length > 0;
