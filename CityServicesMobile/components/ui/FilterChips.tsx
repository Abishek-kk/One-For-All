import { ScrollView, StyleSheet } from 'react-native';

import { theme } from '@/theme';

import { ChoiceChip } from './ChoiceChip';

export interface FilterOption<Value extends string> {
  value: Value;
  label: string;
  count?: number;
}

export interface FilterChipsProps<Value extends string> {
  options: FilterOption<Value>[];
  value: Value;
  onChange: (value: Value) => void;
  accessibilityLabel: string;
}

/** Horizontally scrolling single-choice filter. */
export function FilterChips<Value extends string>({
  options,
  value,
  onChange,
  accessibilityLabel,
}: FilterChipsProps<Value>) {
  return (
    <ScrollView
      horizontal
      showsHorizontalScrollIndicator={false}
      contentContainerStyle={styles.row}
      accessibilityRole="radiogroup"
      accessibilityLabel={accessibilityLabel}
    >
      {options.map((option) => (
        <ChoiceChip
          key={option.value}
          label={option.count !== undefined ? `${option.label} (${option.count})` : option.label}
          selected={option.value === value}
          onPress={() => onChange(option.value)}
        />
      ))}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  row: {
    gap: theme.spacing.sm,
    paddingVertical: theme.spacing.xxs,
  },
});
