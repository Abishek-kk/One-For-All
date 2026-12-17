import { StyleSheet, View } from 'react-native';

import { AppText } from '@/components/ui';
import { theme, type ColorToken, type TypographyVariant } from '@/theme';

export interface BulletListProps {
  items: string[];
  variant?: TypographyVariant;
  color?: ColorToken;
}

export function BulletList({ items, variant = 'label', color = 'textSecondary' }: BulletListProps) {
  return (
    <View style={styles.list}>
      {items.map((item, index) => (
        <View key={`${index}-${item}`} style={styles.row}>
          <AppText variant={variant} color={color}>
            •
          </AppText>
          <AppText variant={variant} color={color} style={styles.text}>
            {item}
          </AppText>
        </View>
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  list: {
    gap: theme.spacing.xxs,
  },
  row: {
    flexDirection: 'row',
    gap: theme.spacing.sm,
  },
  text: {
    flex: 1,
  },
});
