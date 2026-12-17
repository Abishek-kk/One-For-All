import type { ReactNode } from 'react';
import { Pressable, StyleSheet, type StyleProp, type ViewStyle } from 'react-native';

import { theme } from '@/theme';

export interface PressableCardProps {
  children: ReactNode;
  onPress: () => void;
  accessibilityLabel: string;
  accessibilityHint?: string;
  /** Emphasise unread or attention-needed items with a left accent. */
  accent?: boolean;
  style?: StyleProp<ViewStyle>;
}

/** Outlined, tappable list item used by every list in the app. */
export function PressableCard({
  children,
  onPress,
  accessibilityLabel,
  accessibilityHint,
  accent = false,
  style,
}: PressableCardProps) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={accessibilityLabel}
      accessibilityHint={accessibilityHint}
      onPress={onPress}
      style={({ pressed }) => [
        styles.card,
        accent && styles.accent,
        pressed && styles.pressed,
        style,
      ]}
    >
      {children}
    </Pressable>
  );
}

const styles = StyleSheet.create({
  card: {
    gap: theme.spacing.sm,
    padding: theme.spacing.lg,
    borderRadius: theme.radius.md,
    borderWidth: theme.sizes.borderWidth,
    borderColor: theme.colors.border,
    backgroundColor: theme.colors.surface,
  },
  accent: {
    borderLeftWidth: 3,
    borderLeftColor: theme.colors.primary,
  },
  pressed: {
    backgroundColor: theme.colors.surfaceMuted,
  },
});
