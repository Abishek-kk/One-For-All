export interface LoginCredentials {
  employeeId: string;
  password: string;
  rememberMe: boolean;
}

export interface Technician {
  employeeId: string;
}

export type LoginResult = { ok: true; technician: Technician } | { ok: false; message: string };

export type LoginField = 'employeeId' | 'password';

export type LoginFieldErrors = Partial<Record<LoginField, string>>;
