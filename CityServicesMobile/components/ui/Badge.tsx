import { StyleSheet, View } from 'react-native';

import { theme, type ColorToken } from '@/theme';

import { AppText } from './AppText';

export interface BadgeProps {
  label: string;
  color: ColorToken;
  background: ColorToken;
  /** Leading dot, useful for statuses. */
  dot?: boolean;
}

export function Badge({ label, color, background, dot = true }: BadgeProps) {
  return (
    <View
      style={[styles.badge, { backgroundColor: theme.colors[background] }]}
      accessible
      accessibilityLabel={label}
    >
      {dot ? <View style={[styles.dot, { backgroundColor: theme.colors[color] }]} /> : null}
      <AppText variant="caption" color={color} style={styles.label} numberOfLines={1}>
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
