import type { LucideIcon } from 'lucide-react-native';
import { Pressable, StyleSheet, View, type PressableProps } from 'react-native';

import { theme, type ColorToken } from '@/theme';

export interface IconButtonProps extends Omit<PressableProps, 'style' | 'children'> {
  icon: LucideIcon;
  /** Required: icon-only buttons need a spoken label. */
  accessibilityLabel: string;
  variant?: 'plain' | 'tinted';
  color?: ColorToken;
  /** Shows a small indicator dot in the top-right corner. */
  showBadge?: boolean;
}

const SIZE = theme.sizes.touchTarget;
const BADGE_SIZE = 10;

export function IconButton({
  icon: Icon,
  variant = 'plain',
  color = 'textPrimary',
  showBadge = false,
  ...rest
}: IconButtonProps) {
  return (
    <Pressable
      accessibilityRole="button"
      style={({ pressed }) => [
        styles.base,
        variant === 'tinted' && styles.tinted,
        pressed && styles.pressed,
      ]}
      {...rest}
    >
      <Icon size={theme.sizes.icon.lg} color={theme.colors[color]} strokeWidth={1.75} />
      {showBadge ? <View style={styles.badge} /> : null}
    </Pressable>
  );
}

const styles = StyleSheet.create({
  base: {
    width: SIZE,
    height: SIZE,
    borderRadius: theme.radius.full,
    alignItems: 'center',
    justifyContent: 'center',
  },
  tinted: {
    backgroundColor: theme.colors.primarySubtle,
  },
  pressed: {
    backgroundColor: theme.colors.surfaceMuted,
  },
  badge: {
    position: 'absolute',
    top: 11,
    right: 12,
    width: BADGE_SIZE,
    height: BADGE_SIZE,
    borderRadius: BADGE_SIZE / 2,
    backgroundColor: theme.colors.error,
    borderWidth: 2,
    borderColor: theme.colors.background,
  },
});
