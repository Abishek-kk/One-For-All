import { Badge } from '@/components/ui';
import { workStatusAppearance } from '@/constants/workStatus';
import type { Appearance } from '@/constants/statusAppearance';
import type { WorkStatus } from '@/types/dashboard';

export interface StatusBadgeProps {
  status: WorkStatus;
}

export function StatusBadge({ status }: StatusBadgeProps) {
  return <AppearanceBadge appearance={workStatusAppearance[status]} />;
}

/** Badge for any status that has an Appearance mapping in constants. */
export function AppearanceBadge({ appearance }: { appearance: Appearance }) {
  return (
    <Badge label={appearance.label} color={appearance.color} background={appearance.subtleColor} />
  );
}
