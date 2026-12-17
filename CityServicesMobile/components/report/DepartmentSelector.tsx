import { StyleSheet, View } from 'react-native';

import { FormField, SelectableTile } from '@/components/ui';
import { departmentIcons, departments } from '@/constants/departments';
import { theme } from '@/theme';
import type { Department } from '@/types/department';

export interface DepartmentSelectorProps {
  value: Department | null;
  onChange: (value: Department) => void;
  error?: string;
  disabled?: boolean;
}

export function DepartmentSelector({ value, onChange, error, disabled }: DepartmentSelectorProps) {
  return (
    <FormField label="Department" error={error}>
      <View style={styles.grid} accessibilityRole="radiogroup" accessibilityLabel="Department">
        {departments.map((department) => (
          <SelectableTile
            key={department}
            title={department}
            icon={departmentIcons[department]}
            selected={value === department}
            onPress={() => onChange(department)}
            disabled={disabled}
          />
        ))}
      </View>
    </FormField>
  );
}

const styles = StyleSheet.create({
  grid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: theme.spacing.md,
  },
});
