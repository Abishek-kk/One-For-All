import { StyleSheet, View } from 'react-native';

import { ChoiceChip, FormField } from '@/components/ui';
import { situationOptions } from '@/constants/incidentOptions';
import { theme } from '@/theme';
import type { IncidentSituation } from '@/types/reports';

export interface SituationSelectorProps {
  value: IncidentSituation | null;
  onChange: (value: IncidentSituation) => void;
  error?: string;
}

export function SituationSelector({ value, onChange, error }: SituationSelectorProps) {
  return (
    <FormField label="Current Situation" error={error}>
      <View
        style={styles.grid}
        accessibilityRole="radiogroup"
        accessibilityLabel="Current situation"
      >
        {situationOptions.map((option) => (
          <View key={option.value} style={styles.cell}>
            <ChoiceChip
              label={option.label}
              dotColor={option.color}
              selected={value === option.value}
              onPress={() => onChange(option.value)}
            />
          </View>
        ))}
      </View>
    </FormField>
  );
}

const styles = StyleSheet.create({
  grid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: theme.spacing.sm,
  },
  cell: {
    flexBasis: '47%',
    flexGrow: 1,
  },
});
