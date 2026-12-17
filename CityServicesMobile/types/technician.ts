import type { Department } from './department';

export interface Technician {
  /** Employee ID, also used as the user id. */
  employeeId: string;
  name: string;
  department: Department;
  designation: string;
  zone: string;
  phone: string;
  email: string;
  supervisor: string;
}
