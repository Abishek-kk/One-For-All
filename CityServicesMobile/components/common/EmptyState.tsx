import type { LucideIcon } from 'lucide-react-native';
import { StyleSheet, View } from 'react-native';

import { AppButton, AppText } from '@/components/ui';
import { theme } from '@/theme';

export interface EmptyStateProps {
  icon: LucideIcon;
  title: string;
  message?: string;
  actionLabel?: string;
  onAction?: () => void;
  tone?: 'neutral' | 'error';
}

/** Centred message for empty lists, errors and unavailable content. */
export function EmptyState({
  icon: Icon,
  title,
  message,
  actionLabel,
  onAction,
  tone = 'neutral',
}: EmptyStateProps) {
  const isError = tone === 'error';
  return (
    <View style={styles.container} accessibilityRole={isError ? 'alert' : undefined}>
      <View style={[styles.iconTile, isError && styles.iconTileError]}>
        <Icon
          size={theme.sizes.icon.xl}
          color={isError ? theme.colors.error : theme.colors.textMuted}
          strokeWidth={1.5}
        />
      </View>
      <AppText variant="heading" align="center">
        {title}
      </AppText>
      {message ? (
        <AppText variant="body" color="textSecondary" align="center" style={styles.message}>
          {message}
        </AppText>
      ) : null}
      {actionLabel && onAction ? (
        <AppButton title={actionLabel} variant="outline" onPress={onAction} style={styles.action} />
      ) : null}
    </View>
  );
}

const ICON_TILE = 64;

const styles = StyleSheet.create({
  container: {
    alignItems: 'center',
    gap: theme.spacing.sm,
    paddingVertical: theme.spacing.xxxl,
    paddingHorizontal: theme.spacing.lg,
  },
  iconTile: {
    width: ICON_TILE,
    height: ICON_TILE,
    borderRadius: ICON_TILE / 2,
    backgroundColor: theme.colors.surfaceMuted,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: theme.spacing.sm,
  },
  iconTileError: {
    backgroundColor: theme.colors.errorSubtle,
  },
  message: {
    maxWidth: 320,
  },
  action: {
    marginTop: theme.spacing.md,
  },
});
