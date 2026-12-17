import { CalendarRange } from 'lucide-react-native';
import { memo } from 'react';
import { StyleSheet, View } from 'react-native';

import { AppearanceBadge, DepartmentTag } from '@/components/common';
import { AppText, PressableCard } from '@/components/ui';
import { planStatusAppearance } from '@/constants/statusAppearance';
import { theme } from '@/theme';
import type { Department } from '@/types/department';
import type { TechnicianPlanView } from '@/types/plans';
import { formatTimeRange } from '@/utils/date';

export interface PlanCardProps {
  plan: TechnicianPlanView;
  ownDepartment: Department;
  onPress: (planId: string) => void;
}

function PlanCardComponent({ plan, ownDepartment, onPress }: PlanCardProps) {
  return (
    <PressableCard
      onPress={() => onPress(plan.id)}
      accessibilityLabel={`${plan.id}: ${plan.title}. ${planStatusAppearance[plan.status].label}.`}
      accessibilityHint="Opens the action plan"
    >
      <View style={styles.badges}>
        <AppearanceBadge appearance={planStatusAppearance[plan.status]} />
        <AppText variant="caption" color="textMuted" style={styles.id}>
          {plan.id}
        </AppText>
      </View>
      <AppText variant="bodyStrong">{plan.title}</AppText>
      <View style={styles.meta}>
        <CalendarRange size={theme.sizes.icon.sm} color={theme.colors.textMuted} />
        <AppText variant="label" color="textSecondary" style={styles.metaText}>
          {formatTimeRange(plan.scheduleStart, plan.scheduleEnd)}
        </AppText>
      </View>
      <View style={styles.departments}>
        {plan.departments.map((department) => (
          <DepartmentTag
            key={department}
            department={department}
            highlighted={department === ownDepartment}
          />
        ))}
      </View>
    </PressableCard>
  );
}

export const PlanCard = memo(PlanCardComponent);

const styles = StyleSheet.create({
  badges: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: theme.spacing.sm,
  },
  id: {
    marginLeft: 'auto',
  },
  meta: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: theme.spacing.xs + theme.spacing.xxs,
  },
  metaText: {
    flex: 1,
  },
  departments: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: theme.spacing.xs,
  },
});
