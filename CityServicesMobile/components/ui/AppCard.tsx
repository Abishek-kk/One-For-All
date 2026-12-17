import { StyleSheet, View, type ViewProps } from 'react-native';

import { theme, type SpacingToken } from '@/theme';

export interface AppCardProps extends ViewProps {
  padding?: SpacingToken;
  /** Outlined cards use a border; flat cards blend into a muted surface. */
  variant?: 'outlined' | 'flat';
}

export function AppCard({ padding = 'lg', variant = 'outlined', style, ...rest }: AppCardProps) {
  return (
    <View
      style={[
        styles.base,
        variant === 'outlined' ? styles.outlined : styles.flat,
        { padding: theme.spacing[padding] },
        style,
      ]}
      {...rest}
    />
  );
}

const styles = StyleSheet.create({
  base: {
    borderRadius: theme.radius.md,
  },
  outlined: {
    backgroundColor: theme.colors.surface,
    borderWidth: theme.sizes.borderWidth,
    borderColor: theme.colors.border,
  },
  flat: {
    backgroundColor: theme.colors.surfaceMuted,
  },
});
