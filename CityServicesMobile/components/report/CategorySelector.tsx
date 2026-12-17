import { StyleSheet, View } from 'react-native';

import { AppText, ChoiceChip, FormField } from '@/components/ui';
import { theme } from '@/theme';
import type { ReportCategory } from '@/types/reports';

export interface CategorySelectorProps {
  /** Options for the chosen department, or null until one is chosen. */
  options: ReportCategory[] | null;
  value: string | null;
  onChange: (categoryId: string) => void;
  error?: string;
  disabled?: boolean;
}

export function CategorySelector({
  options,
  value,
  onChange,
  error,
  disabled,
}: CategorySelectorProps) {
  return (
    <FormField label="Category" error={error}>
      {options ? (
        <View style={styles.chips} accessibilityRole="radiogroup" accessibilityLabel="Category">
          {options.map((category) => (
            <ChoiceChip
              key={category.id}
              label={category.label}
              selected={value === category.id}
              onPress={() => onChange(category.id)}
              disabled={disabled}
            />
          ))}
        </View>
      ) : (
        <View style={styles.placeholder}>
          <AppText variant="label" color="textMuted">
            Select a department to see its categories.
          </AppText>
        </View>
      )}
    </FormField>
  );
}

const styles = StyleSheet.create({
  chips: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: theme.spacing.sm,
  },
  placeholder: {
    padding: theme.spacing.lg,
    borderRadius: theme.radius.md,
    borderWidth: theme.sizes.borderWidth,
    borderStyle: 'dashed',
    borderColor: theme.colors.borderStrong,
  },
});
