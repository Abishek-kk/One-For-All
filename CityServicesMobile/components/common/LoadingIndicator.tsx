import { ActivityIndicator, StyleSheet, View } from 'react-native';

import { AppText } from '@/components/ui/AppText';
import { theme, type ColorToken } from '@/theme';

export interface LoadingIndicatorProps {
  message?: string;
  size?: 'small' | 'large';
  color?: ColorToken;
  /** Expand to fill the parent and centre the indicator. */
  fullScreen?: boolean;
}

export function LoadingIndicator({
  message,
  size = 'large',
  color = 'primary',
  fullScreen = false,
}: LoadingIndicatorProps) {
  return (
    <View
      style={[styles.container, fullScreen && styles.fullScreen]}
      accessibilityRole="progressbar"
      accessibilityLabel={message ?? 'Loading'}
    >
      <ActivityIndicator size={size} color={theme.colors[color]} />
      {message ? (
        <AppText variant="label" color="textMuted" align="center">
          {message}
        </AppText>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    alignItems: 'center',
    justifyContent: 'center',
    gap: theme.spacing.md,
    padding: theme.spacing.lg,
  },
  fullScreen: {
    flex: 1,
  },
});
