import { CircleCheckBig, History, House } from 'lucide-react-native';
import { StyleSheet, View } from 'react-native';

import { AiImpactSummary } from '@/components/intelligence';
import { AppButton, AppText } from '@/components/ui';
import { theme } from '@/theme';
import type { Submission } from '@/types/reports';
import { analysisIncidentId } from '@/utils/intelligence';

import { ReportSummary } from './ReportSummary';

export interface SubmissionConfirmationProps {
  submission: Submission;
  onDone: () => void;
  onViewHistory: () => void;
}

export function SubmissionConfirmation({
  submission,
  onDone,
  onViewHistory,
}: SubmissionConfirmationProps) {
  const isIncident = submission.type === 'incident';
  const serverIncidentId = isIncident ? submission.serverIncidentId : null;
  const incidentId = analysisIncidentId(submission);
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
          {isIncident ? 'Incident reported' : 'Planned work submitted'}
        </AppText>
        <AppText variant="body" color="textSecondary" align="center">
          {serverIncidentId
            ? 'Urban ATC is analysing its impact now. The result appears below when it is ready.'
            : isIncident
              ? 'Urban ATC will assess the impact and coordinate a response.'
              : 'Urban ATC will check it against other planned work before approval.'}
        </AppText>
      </View>

      <View style={styles.reference}>
        <AppText variant="caption" color="textMuted">
          Report ID
        </AppText>
        <AppText variant="title" color="primary" selectable style={styles.referenceId}>
          {submission.id}
        </AppText>
      </View>

      <ReportSummary submission={submission} />

      {incidentId ? <AiImpactSummary incidentId={incidentId} /> : null}

      <AppText variant="caption" color="textMuted" align="center">
        {serverIncidentId
          ? 'Sent to the Urban ATC server. Photos stay on this device: photo upload is not available yet.'
          : 'Demo build: the report and photos are stored on this device only.'}
      </AppText>

      <View style={styles.actions}>
        <AppButton title="Done" icon={House} fullWidth onPress={onDone} />
        <AppButton
          title="View History"
          icon={History}
          variant="outline"
          fullWidth
          onPress={onViewHistory}
        />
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
