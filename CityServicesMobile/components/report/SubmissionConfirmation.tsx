import { CircleCheckBig, House, Plus } from 'lucide-react-native';
import { StyleSheet, View } from 'react-native';

import { AppButton, AppText } from '@/components/ui';
import { theme } from '@/theme';
import type { IncidentSubmission } from '@/types/incident';

import { ReportSummary } from './ReportSummary';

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
  const { reportId, report, evidence } = submission;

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

      <ReportSummary
        report={report}
        photoUris={evidence.imageUrls}
        location={evidence}
        workerId={evidence.workerId}
      />

      <AppText variant="caption" color="textMuted" align="center">
        Preview build: this report and its photos were not sent to a server.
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
  actions: {
    gap: theme.spacing.md,
  },
});
