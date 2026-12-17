import { BrainCircuit, CloudOff } from 'lucide-react-native';
import { StyleSheet, View } from 'react-native';

import { AppButton, AppText } from '@/components/ui';
import { ApiError } from '@/services/apiError';
import { theme } from '@/theme';

export interface IntelligenceUnavailableProps {
  error: unknown;
  onRetry?: () => void;
}

/** Compact error state for AI analysis: not connected to the server, no access, or a
 * failed request (with retry). Never shows invented results in their place. */
export function IntelligenceUnavailable({ error, onRetry }: IntelligenceUnavailableProps) {
  const code = error instanceof ApiError ? error.code : null;
  const notConnected = code === 'not_configured';
  const final = notConnected || code === 'forbidden' || code === 'not_found';
  const Icon = notConnected ? BrainCircuit : CloudOff;
  return (
    <View style={styles.box} accessibilityRole={final ? undefined : 'alert'}>
      <View style={styles.title}>
        <Icon size={theme.sizes.icon.md} color={theme.colors.textSecondary} />
        <AppText variant="bodyStrong" style={styles.flex}>
          {notConnected ? 'AI analysis unavailable' : 'Could not load the AI analysis'}
        </AppText>
      </View>
      <AppText variant="label" color="textSecondary">
        {error instanceof ApiError ? error.message : 'Check your connection and try again.'}
      </AppText>
      {notConnected ? (
        <AppText variant="caption" color="textMuted">
          Connect the app to the Urban ATC server (EXPO_PUBLIC_API_URL and
          EXPO_PUBLIC_FIREBASE_API_KEY) to see real analysis results.
        </AppText>
      ) : null}
      {!final && onRetry ? (
        <AppButton title="Try Again" variant="outline" size="sm" onPress={onRetry} />
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  box: {
    gap: theme.spacing.sm,
    padding: theme.spacing.lg,
    borderRadius: theme.radius.md,
    backgroundColor: theme.colors.surfaceMuted,
  },
  title: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: theme.spacing.sm,
  },
  flex: {
    flex: 1,
  },
});
