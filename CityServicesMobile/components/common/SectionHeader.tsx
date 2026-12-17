import { Pressable, StyleSheet, View } from 'react-native';

import { AppText } from '@/components/ui';
import { theme } from '@/theme';

export interface SectionHeaderProps {
  title: string;
  actionLabel?: string;
  onActionPress?: () => void;
}

export function SectionHeader({ title, actionLabel, onActionPress }: SectionHeaderProps) {
  return (
    <View style={styles.row}>
      <AppText variant="heading" accessibilityRole="header">
        {title}
      </AppText>
      {actionLabel && onActionPress ? (
        <Pressable
          accessibilityRole="button"
          onPress={onActionPress}
          hitSlop={theme.spacing.sm}
          style={styles.action}
        >
          {({ pressed }) => (
            <AppText variant="label" color="primary" style={pressed && styles.pressed}>
              {actionLabel}
            </AppText>
          )}
        </Pressable>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    minHeight: theme.sizes.touchTarget - theme.spacing.sm,
  },
  action: {
    minHeight: theme.sizes.touchTarget - theme.spacing.sm,
    justifyContent: 'center',
  },
  pressed: {
    textDecorationLine: 'underline',
  },
});
