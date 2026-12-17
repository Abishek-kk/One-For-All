import { StyleSheet, View } from 'react-native';

import { ChoiceChip, FormField } from '@/components/ui';
import { durationOptions } from '@/constants/incidentOptions';
import { theme } from '@/theme';
import type { DurationOption } from '@/types/incident';

export interface DurationSelectorProps {
  value: DurationOption | null;
  /** Called with the tapped option; tapping the selected option again clears it. */
  onToggle: (value: DurationOption) => void;
  disabled?: boolean;
}

export function DurationSelector({ value, onToggle, disabled }: DurationSelectorProps) {
  return (
    <FormField
      label="Expected Duration"
      optional
      helperText={value ? 'Tap the selected option again to clear it.' : undefined}
    >
      <View
        style={styles.chips}
        accessibilityRole="radiogroup"
        accessibilityLabel="Expected Duration, optional"
      >
        {durationOptions.map((option) => (
          <ChoiceChip
            key={option.value}
            label={option.label}
            selected={value === option.value}
            onPress={() => onToggle(option.value)}
            disabled={disabled}
          />
        ))}
      </View>
    </FormField>
  );
}

const styles = StyleSheet.create({
  chips: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: theme.spacing.sm,
  },
});
