import { StyleSheet, View } from 'react-native';

import { Checkbox, FormField } from '@/components/ui';
import { requirementOptions } from '@/constants/incidentOptions';
import { theme } from '@/theme';
import type { CoordinationRequirement } from '@/types/reports';

export interface RequirementsSelectorProps {
  value: CoordinationRequirement[];
  onChange: (value: CoordinationRequirement[]) => void;
}

/** What other departments need to know or arrange for this work. */
export function RequirementsSelector({ value, onChange }: RequirementsSelectorProps) {
  const toggle = (requirement: CoordinationRequirement, checked: boolean) =>
    onChange(checked ? [...value, requirement] : value.filter((item) => item !== requirement));

  return (
    <FormField
      label="Coordination Needed"
      optional
      helperText="Tick everything this work will need, so other departments can plan around it."
    >
      <View style={styles.list}>
        {requirementOptions.map((option) => (
          <Checkbox
            key={option.value}
            label={option.label}
            checked={value.includes(option.value)}
            onChange={(checked) => toggle(option.value, checked)}
          />
        ))}
      </View>
    </FormField>
  );
}

const styles = StyleSheet.create({
  list: {
    paddingHorizontal: theme.spacing.md,
    borderRadius: theme.radius.md,
    borderWidth: theme.sizes.borderWidth,
    borderColor: theme.colors.border,
    backgroundColor: theme.colors.surface,
  },
});
