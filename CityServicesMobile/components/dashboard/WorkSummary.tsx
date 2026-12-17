import {
  CircleCheckBig,
  ClipboardCheck,
  Clock,
  Wrench,
  type LucideIcon,
} from 'lucide-react-native';
import { Pressable, StyleSheet, View } from 'react-native';

import { SectionHeader } from '@/components/common';
import { AppText } from '@/components/ui';
import { workStatusAppearance, workStatusOrder } from '@/constants/workStatus';
import { theme } from '@/theme';
import type { WorkStatus, WorkSummaryCounts } from '@/types/dashboard';

export interface WorkSummaryProps {
  title: string;
  counts: WorkSummaryCounts;
  labels: Record<WorkStatus, string>;
  onSelect: (status: WorkStatus) => void;
}

const statusIcons: Record<WorkStatus, LucideIcon> = {
  pending: Clock,
  approved: ClipboardCheck,
  in_progress: Wrench,
  completed: CircleCheckBig,
};

const ICON_TILE = 36;

export function WorkSummary({ title, counts, labels, onSelect }: WorkSummaryProps) {
  return (
    <View style={styles.section}>
      <SectionHeader title={title} />
      <View style={styles.grid}>
        {workStatusOrder.map((status) => {
          const { color, subtleColor } = workStatusAppearance[status];
          const Icon = statusIcons[status];
          return (
            <Pressable
              key={status}
              accessibilityRole="button"
              accessibilityLabel={`${labels[status]}: ${counts[status]}`}
              accessibilityHint="Shows these tasks"
              onPress={() => onSelect(status)}
              style={({ pressed }) => [styles.tile, pressed && styles.tilePressed]}
            >
              <View style={[styles.iconTile, { backgroundColor: theme.colors[subtleColor] }]}>
                <Icon size={theme.sizes.icon.md} color={theme.colors[color]} strokeWidth={2} />
              </View>
              <View style={styles.text}>
                <AppText variant="title">{counts[status]}</AppText>
                <AppText variant="caption" color="textSecondary" numberOfLines={1}>
                  {labels[status]}
                </AppText>
              </View>
            </Pressable>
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
    flexBasis: '47%',
    flexGrow: 1,
    flexDirection: 'row',
    alignItems: 'center',
    gap: theme.spacing.md,
    padding: theme.spacing.md,
    minHeight: theme.sizes.touchTarget + theme.spacing.md,
    borderRadius: theme.radius.md,
    borderWidth: theme.sizes.borderWidth,
    borderColor: theme.colors.border,
    backgroundColor: theme.colors.surface,
  },
  tilePressed: {
    backgroundColor: theme.colors.surfaceMuted,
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
