import { StyleSheet, View } from 'react-native';

import { AppearanceBadge } from '@/components/common';
import { AppText, Badge } from '@/components/ui';
import { departmentIcons } from '@/constants/departments';
import {
  departmentForCode,
  departmentImpactText,
  impactStatusAppearance,
  serverDepartmentCodes,
} from '@/constants/intelligence';
import { theme } from '@/theme';
import type { IncidentAnalysis } from '@/types/intelligence';

export interface DepartmentImpactsProps {
  analysis: IncidentAnalysis;
  /** Short form for summaries: one line per department. */
  compact?: boolean;
}

/** All four departments: the primary one, those with a possible or confirmed impact, and
 * those with none identified. */
export function DepartmentImpacts({ analysis, compact = false }: DepartmentImpactsProps) {
  return (
    <View style={styles.list}>
      {serverDepartmentCodes.map((code) => {
        const department = departmentForCode[code];
        const Icon = departmentIcons[department];
        const affected = analysis.affected_departments.find((d) => d.department === code);
        const primary = analysis.primary_department === code;
        return (
          <View key={code} style={styles.row}>
            <Icon
              size={theme.sizes.icon.md}
              color={primary || affected ? theme.colors.primary : theme.colors.textMuted}
            />
            <View style={styles.text}>
              <AppText
                variant="bodyStrong"
                color={primary || affected ? 'textPrimary' : 'textMuted'}
              >
                {department}
              </AppText>
              {primary ? (
                <AppText variant="label" color="textSecondary">
                  Primary incident department
                </AppText>
              ) : affected ? (
                <AppText variant="label" color="textSecondary">
                  {departmentImpactText[affected.status]}
                  {compact ? '' : ` · ${affected.impact_ids.join(', ')}`}
                </AppText>
              ) : (
                <AppText variant="label" color="textMuted">
                  No identified impact
                </AppText>
              )}
            </View>
            {primary ? (
              <Badge label="Primary" color="onPrimary" background="primary" dot={false} />
            ) : affected ? (
              <AppearanceBadge appearance={impactStatusAppearance[affected.status]} />
            ) : null}
          </View>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  list: {
    gap: theme.spacing.md,
  },
  row: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: theme.spacing.md,
  },
  text: {
    flex: 1,
    gap: theme.spacing.xxs,
  },
});
