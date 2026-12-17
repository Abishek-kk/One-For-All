import {
  CircleCheckBig,
  ClipboardCheck,
  Clock,
  Wrench,
  type LucideIcon,
} from 'lucide-react-native';
import { StyleSheet, View } from 'react-native';

import { AppText } from '@/components/ui';
import { workStatusAppearance, workStatusOrder } from '@/constants/workStatus';
import { theme } from '@/theme';
import type { WorkStatus, WorkSummaryCounts } from '@/types/dashboard';

import { SectionHeader } from './SectionHeader';

export interface WorkSummaryProps {
  counts: WorkSummaryCounts;
}

const statusIcons: Record<WorkStatus, LucideIcon> = {
  pending: Clock,
  approved: ClipboardCheck,
  in_progress: Wrench,
  completed: CircleCheckBig,
};

const ICON_TILE = 36;

export function WorkSummary({ counts }: WorkSummaryProps) {
  return (
    <View style={styles.section}>
      <SectionHeader title="Work Summary" />
      <View style={styles.grid}>
        {workStatusOrder.map((status) => {
          const { label, color, subtleColor } = workStatusAppearance[status];
          const Icon = statusIcons[status];

          return (
            <View
              key={status}
              style={styles.tile}
              accessible
              accessibilityLabel={`${label}: ${counts[status]}`}
            >
              <View style={[styles.iconTile, { backgroundColor: theme.colors[subtleColor] }]}>
                <Icon size={theme.sizes.icon.md} color={theme.colors[color]} strokeWidth={2} />
              </View>
              <View style={styles.text}>
                <AppText variant="title">{counts[status]}</AppText>
                <AppText variant="caption" color="textSecondary" numberOfLines={1}>
                  {label}
                </AppText>
              </View>
            </View>
          );
        })}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  section: {
    gap: theme.spacing.sm,
  },
  grid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: theme.spacing.md,
  },
  tile: {
    // Two columns: half the row minus half the gap.
    flexBasis: '47%',
    flexGrow: 1,
    flexDirection: 'row',
    alignItems: 'center',
    gap: theme.spacing.md,
    padding: theme.spacing.md,
    borderRadius: theme.radius.md,
    borderWidth: theme.sizes.borderWidth,
    borderColor: theme.colors.border,
    backgroundColor: theme.colors.surface,
  },
  iconTile: {
    width: ICON_TILE,
    height: ICON_TILE,
    borderRadius: theme.radius.md,
    alignItems: 'center',
    justifyContent: 'center',
  },
  text: {
    flex: 1,
  },
});
