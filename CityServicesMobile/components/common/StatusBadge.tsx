import { StyleSheet, View } from 'react-native';

import { AppText } from '@/components/ui';
import { workStatusAppearance } from '@/constants/workStatus';
import { theme } from '@/theme';
import type { WorkStatus } from '@/types/dashboard';

export interface StatusBadgeProps {
  status: WorkStatus;
}

export function StatusBadge({ status }: StatusBadgeProps) {
  const { label, color, subtleColor } = workStatusAppearance[status];

  return (
    <View
      style={[styles.badge, { backgroundColor: theme.colors[subtleColor] }]}
      accessibilityLabel={`Status: ${label}`}
    >
      <View style={[styles.dot, { backgroundColor: theme.colors[color] }]} />
      <AppText variant="caption" color={color} style={styles.label}>
        {label}
      </AppText>
    </View>
  );
}

const DOT_SIZE = 6;

const styles = StyleSheet.create({
  badge: {
    flexDirection: 'row',
    alignItems: 'center',
    alignSelf: 'flex-start',
    gap: theme.spacing.xs + theme.spacing.xxs,
    paddingHorizontal: theme.spacing.sm,
    paddingVertical: theme.spacing.xxs,
    borderRadius: theme.radius.sm,
  },
  dot: {
    width: DOT_SIZE,
    height: DOT_SIZE,
    borderRadius: DOT_SIZE / 2,
  },
  label: {
    fontWeight: theme.fontWeights.semibold,
  },
});
