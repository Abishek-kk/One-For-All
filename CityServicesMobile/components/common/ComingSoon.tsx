import type { LucideIcon } from 'lucide-react-native';
import { StyleSheet, View } from 'react-native';

import { AppText } from '@/components/ui';
import { theme } from '@/theme';

export interface ComingSoonProps {
  icon: LucideIcon;
  title: string;
  message?: string;
}

/** Placeholder body for sections scheduled for a later release. */
export function ComingSoon({
  icon: Icon,
  title,
  message = 'This section will be available in an upcoming update.',
}: ComingSoonProps) {
  return (
    <View style={styles.container}>
      <View style={styles.iconTile}>
        <Icon size={theme.sizes.icon.xl} color={theme.colors.textMuted} strokeWidth={1.5} />
      </View>
      <AppText variant="heading" align="center">
        {title}
      </AppText>
      <AppText variant="body" color="textSecondary" align="center" style={styles.message}>
        {message}
      </AppText>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    alignItems: 'center',
    gap: theme.spacing.sm,
    paddingVertical: theme.spacing.xxxl,
  },
  iconTile: {
    width: 64,
    height: 64,
    borderRadius: theme.radius.full,
    backgroundColor: theme.colors.surfaceMuted,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: theme.spacing.sm,
  },
  message: {
    maxWidth: 320,
  },
});
