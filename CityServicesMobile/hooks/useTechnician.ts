import { useAuthStore } from '@/store/authStore';
import type { Technician } from '@/types/technician';

/**
 * The signed-in technician. Only call inside the authenticated area; during the
 * moment after sign-out it returns the last technician until screens unmount.
 */
export function useTechnician(): Technician {
  const technician = useAuthStore((state) => state.session?.technician ?? state.lastTechnician);
  if (!technician) {
    throw new Error('useTechnician() was called outside the authenticated area.');
  }
  return technician;
}
