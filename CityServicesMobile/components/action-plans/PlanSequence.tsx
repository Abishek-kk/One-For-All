import { Lock } from 'lucide-react-native';
import { StyleSheet, View } from 'react-native';

import { AppText } from '@/components/ui';
import { theme } from '@/theme';
import type { PlanStepView } from '@/types/plans';
import { formatTimeRange } from '@/utils/date';

export interface PlanSequenceProps {
  steps: PlanStepView[];
}

/**
 * Ordered work sequence. Other departments' steps show only who and when;
 * their instructions are not shared with this technician.
 */
export function PlanSequence({ steps }: PlanSequenceProps) {
  return (
    <View style={styles.list}>
      {steps.map((step) => (
        <View
          key={step.order}
          style={[styles.step, step.isOwnDepartment && styles.stepOwn]}
          accessible
          accessibilityLabel={`Step ${step.order}. ${step.department}. ${step.title ?? 'Handled by this department'}.`}
        >
          <View style={[styles.number, step.isOwnDepartment && styles.numberOwn]}>
            <AppText
              variant="label"
              color={step.isOwnDepartment ? 'onPrimary' : 'textSecondary'}
              style={styles.numberText}
            >
              {step.order}
            </AppText>
          </View>
          <View style={styles.body}>
            {step.title ? (
              <AppText variant="bodyStrong">{step.title}</AppText>
            ) : (
              <View style={styles.redacted}>
                <Lock size={theme.sizes.icon.sm} color={theme.colors.textMuted} />
                <AppText variant="label" color="textMuted">
                  Coordinated step
                </AppText>
              </View>
            )}
            <AppText variant="caption" color={step.isOwnDepartment ? 'primary' : 'textSecondary'}>
              {step.isOwnDepartment ? 'Your department' : step.department}
            </AppText>
            <AppText variant="caption" color="textMuted">
              {formatTimeRange(step.startsAt, step.endsAt)}
            </AppText>
          </View>
        </View>
      ))}
    </View>
  );
}

const NUMBER = 28;

const styles = StyleSheet.create({
  list: {
    gap: theme.spacing.sm,
  },
  step: {
    flexDirection: 'row',
    gap: theme.spacing.md,
    padding: theme.spacing.md,
    borderRadius: theme.radius.md,
    backgroundColor: theme.colors.surfaceMuted,
  },
  stepOwn: {
    backgroundColor: theme.colors.primarySubtle,
  },
  number: {
    width: NUMBER,
    height: NUMBER,
    borderRadius: NUMBER / 2,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: theme.colors.surface,
  },
  numberOwn: {
    backgroundColor: theme.colors.primary,
  },
  numberText: {
    fontWeight: theme.fontWeights.bold,
  },
  body: {
    flex: 1,
    gap: theme.spacing.xxs,
  },
  redacted: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: theme.spacing.xs,
  },
});
