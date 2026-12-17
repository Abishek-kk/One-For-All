import { CircleCheckBig, House, Plus } from 'lucide-react-native';
import { Fragment } from 'react';
import { StyleSheet, View } from 'react-native';

import { AppButton, AppCard, AppText, Divider } from '@/components/ui';
import { findCategoryLabel } from '@/constants/incidentCategories';
import {
  durationOptions,
  reportTypeOptions,
  severityAppearance,
  severityScale,
} from '@/constants/incidentOptions';
import { theme } from '@/theme';
import type { IncidentSubmission } from '@/types/incident';

export interface SubmissionConfirmationProps {
  submission: IncidentSubmission;
  onNewReport: () => void;
  onDone: () => void;
}

export function SubmissionConfirmation({
  submission,
  onNewReport,
  onDone,
}: SubmissionConfirmationProps) {
  const { reportId, report } = submission;
  const duration = durationOptions.find((option) => option.value === report.expectedDuration);

  const summary: { label: string; value: string }[] = [
    { label: 'Type', value: reportTypeOptions[report.reportType].label },
    { label: 'Department', value: report.department },
    { label: 'Category', value: findCategoryLabel(report.department, report.categoryId) },
    {
      label: severityScale[report.reportType].fieldLabel,
      value: severityAppearance[report.severity].label,
    },
    ...(duration ? [{ label: 'Expected Duration', value: duration.label }] : []),
  ];

  return (
    <View style={styles.container}>
      <View style={styles.hero} accessibilityRole="alert">
        <View style={styles.iconTile}>
          <CircleCheckBig
            size={theme.sizes.icon.xl}
            color={theme.colors.success}
            strokeWidth={1.75}
          />
        </View>
        <AppText variant="title" align="center" accessibilityRole="header">
          Report submitted
        </AppText>
        <AppText variant="body" color="textSecondary" align="center">
          Keep this reference number for any follow-up.
        </AppText>
      </View>

      <View style={styles.reference}>
        <AppText variant="caption" color="textMuted">
          Report ID
        </AppText>
        <AppText variant="title" color="primary" selectable style={styles.referenceId}>
          {reportId}
        </AppText>
      </View>

      <AppCard padding="none">
        <View style={styles.summaryTitle}>
          <AppText variant="bodyStrong" numberOfLines={2}>
            {report.title}
          </AppText>
        </View>
        {summary.map((row) => (
          <Fragment key={row.label}>
            <Divider style={styles.divider} />
            <View style={styles.row}>
              <AppText variant="label" color="textMuted">
                {row.label}
              </AppText>
              <AppText variant="label" style={styles.rowValue}>
                {row.value}
              </AppText>
            </View>
          </Fragment>
        ))}
      </AppCard>

      <AppText variant="caption" color="textMuted" align="center">
        Preview build: this report was not sent to a server.
      </AppText>

      <View style={styles.actions}>
        <AppButton title="Submit another report" icon={Plus} fullWidth onPress={onNewReport} />
        <AppButton title="Back to Home" icon={House} variant="outline" fullWidth onPress={onDone} />
      </View>
    </View>
  );
}

const ICON_TILE = 64;

const styles = StyleSheet.create({
  container: {
    gap: theme.spacing.xl,
  },
  hero: {
    alignItems: 'center',
    gap: theme.spacing.sm,
  },
  iconTile: {
    width: ICON_TILE,
    height: ICON_TILE,
    borderRadius: ICON_TILE / 2,
    backgroundColor: theme.colors.successSubtle,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: theme.spacing.xs,
  },
  reference: {
    alignItems: 'center',
    gap: theme.spacing.xxs,
    paddingVertical: theme.spacing.lg,
    borderRadius: theme.radius.md,
    backgroundColor: theme.colors.primarySubtle,
  },
  referenceId: {
    letterSpacing: 1,
  },
  summaryTitle: {
    padding: theme.spacing.lg,
  },
  divider: {
    marginHorizontal: theme.spacing.lg,
  },
  row: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    gap: theme.spacing.lg,
    paddingHorizontal: theme.spacing.lg,
    paddingVertical: theme.spacing.md,
  },
  rowValue: {
    flex: 1,
    textAlign: 'right',
  },
  actions: {
    gap: theme.spacing.md,
  },
});
