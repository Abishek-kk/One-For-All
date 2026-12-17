import { CalendarClock, TriangleAlert, type LucideIcon } from 'lucide-react-native';
import { StyleSheet, View } from 'react-native';

import { FormField, SelectableTile } from '@/components/ui';
import { reportTypeOptions } from '@/constants/incidentOptions';
import { theme } from '@/theme';
import type { ReportType } from '@/types/incident';

export interface ReportTypeSelectorProps {
  value: ReportType | null;
  onChange: (value: ReportType) => void;
  error?: string;
  disabled?: boolean;
}

const icons: Record<ReportType, LucideIcon> = {
  planned: CalendarClock,
  incident: TriangleAlert,
};

const order: ReportType[] = ['planned', 'incident'];

export function ReportTypeSelector({ value, onChange, error, disabled }: ReportTypeSelectorProps) {
  return (
    <FormField label="Report Type" error={error}>
      <View style={styles.grid} accessibilityRole="radiogroup" accessibilityLabel="Report Type">
        {order.map((type) => (
          <SelectableTile
            key={type}
            title={reportTypeOptions[type].label}
            description={reportTypeOptions[type].description}
            icon={icons[type]}
            selected={value === type}
            onPress={() => onChange(type)}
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
