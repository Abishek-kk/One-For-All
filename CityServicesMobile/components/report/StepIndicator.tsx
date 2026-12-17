import { StyleSheet, View } from 'react-native';

import { AppText } from '@/components/ui';
import { theme } from '@/theme';

export interface StepIndicatorProps {
  steps: string[];
  /** Zero-based index of the current step. */
  current: number;
}

export function StepIndicator({ steps, current }: StepIndicatorProps) {
  return (
    <View
      style={styles.container}
      accessible
      accessibilityLabel={`Step ${current + 1} of ${steps.length}: ${steps[current]}`}
    >
      <View style={styles.bars}>
        {steps.map((step, index) => (
          <View key={step} style={[styles.bar, index <= current && styles.barActive]} />
        ))}
      </View>
      <AppText variant="caption" color="textMuted">
        Step {current + 1} of {steps.length} ·{' '}
        <AppText variant="caption" color="textPrimary" style={styles.stepName}>
          {steps[current]}
        </AppText>
      </AppText>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    gap: theme.spacing.sm,
  },
  bars: {
    flexDirection: 'row',
    gap: theme.spacing.xs,
  },
  bar: {
    flex: 1,
    height: 4,
    borderRadius: 2,
    backgroundColor: theme.colors.border,
  },
  barActive: {
    backgroundColor: theme.colors.primary,
  },
  stepName: {
    fontWeight: theme.fontWeights.semibold,
  },
});
