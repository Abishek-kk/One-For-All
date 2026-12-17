import type { ReactNode } from 'react';
import { StyleSheet, View } from 'react-native';

import { AppText } from '@/components/ui/AppText';
import { theme } from '@/theme';

export interface AppHeaderProps {
  title: string;
  subtitle?: string;
  /** Element on the leading side, e.g. a back button. */
  left?: ReactNode;
  /** Element on the trailing side, e.g. an action button. */
  right?: ReactNode;
  bordered?: boolean;
}

export function AppHeader({ title, subtitle, left, right, bordered = true }: AppHeaderProps) {
  return (
    <View style={[styles.container, bordered && styles.bordered]}>
      {left ? <View style={styles.side}>{left}</View> : null}
      <View style={styles.titles}>
        <AppText variant="heading" numberOfLines={1} accessibilityRole="header">
          {title}
        </AppText>
        {subtitle ? (
          <AppText variant="caption" color="textMuted" numberOfLines={1}>
            {subtitle}
          </AppText>
        ) : null}
      </View>
      {right ? <View style={styles.side}>{right}</View> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    minHeight: theme.sizes.headerHeight,
    flexDirection: 'row',
    alignItems: 'center',
    gap: theme.spacing.md,
    paddingHorizontal: theme.screenPadding,
    paddingVertical: theme.spacing.sm,
    backgroundColor: theme.colors.surface,
  },
  bordered: {
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: theme.colors.borderStrong,
  },
  titles: {
    flex: 1,
  },
  side: {
    minWidth: theme.sizes.touchTarget,
    minHeight: theme.sizes.touchTarget,
    justifyContent: 'center',
  },
});
