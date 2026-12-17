import { StyleSheet, View } from 'react-native';

import { ChoiceChip, FormField } from '@/components/ui';
import { severityAppearance, severityScale } from '@/constants/incidentOptions';
import { theme } from '@/theme';
import type { ReportType, Severity } from '@/types/incident';

export interface SeveritySelectorProps {
  /** Planned work shows an operational priority scale; incidents show severity. */
  reportType: ReportType | null;
  value: Severity | null;
  onChange: (value: Severity) => void;
  error?: string;
  disabled?: boolean;
}

export function SeveritySelector({
  reportType,
  value,
  onChange,
  error,
  disabled,
}: SeveritySelectorProps) {
  const scale = severityScale[reportType ?? 'incident'];
  const description = value ? scale.descriptions[value] : undefined;
  const columnBasis = scale.options.length === 3 ? '30%' : '47%';

  return (
    <FormField
      label={scale.fieldLabel}
      error={error}
      helperText={description ?? 'Choose the level that best matches the situation.'}
    >
      <View
        style={styles.grid}
        accessibilityRole="radiogroup"
        accessibilityLabel={scale.fieldLabel}
      >
        {scale.options.map((severity) => {
          const appearance = severityAppearance[severity];
          return (
            <View key={severity} style={[styles.cell, { flexBasis: columnBasis }]}>
              <ChoiceChip
                label={appearance.label}
                dotColor={appearance.color}
                selectedColor={appearance.color}
                selectedBackground={appearance.subtleColor}
                selected={value === severity}
                onPress={() => onChange(severity)}
                disabled={disabled}
              />
            </View>
          );
        })}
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
    flexGrow: 1,
  },
});
