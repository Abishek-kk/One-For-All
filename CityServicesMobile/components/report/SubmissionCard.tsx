import { router } from 'expo-router';
import { BrainCircuit, ChevronRight } from 'lucide-react-native';
import { memo } from 'react';
import { StyleSheet, View } from 'react-native';

import { AppearanceBadge } from '@/components/common';
import { AppCard, AppText, PressableCard } from '@/components/ui';
import { reportTypeOptions } from '@/constants/incidentOptions';
import { submissionStatusAppearance } from '@/constants/statusAppearance';
import { theme } from '@/theme';
import type { Submission } from '@/types/reports';
import { formatDateTime } from '@/utils/date';

export interface SubmissionCardProps {
  submission: Submission;
}

function SubmissionCardComponent({ submission }: SubmissionCardProps) {
  // Incidents stored on the Urban ATC server open their details and AI analysis.
  const serverIncidentId = submission.type === 'incident' ? submission.serverIncidentId : null;
  const onPress = serverIncidentId
    ? () => router.push({ pathname: '/incidents/[id]', params: { id: serverIncidentId } })
    : undefined;
  const content = (
    <>
      <View style={styles.badges}>
        <AppearanceBadge appearance={submissionStatusAppearance[submission.status]} />
        <AppText variant="caption" color="textMuted" style={styles.id}>
          {submission.id}
        </AppText>
      </View>
      <AppText variant="bodyStrong">{submission.title}</AppText>
      <AppText variant="label" color="textSecondary">
        {reportTypeOptions[submission.type].label} · {formatDateTime(submission.submittedAt)}
      </AppText>
      {submission.statusNote ? (
        <AppText
          variant="label"
          color={submission.status === 'returned' ? 'error' : 'textSecondary'}
        >
          {submission.statusNote}
        </AppText>
      ) : null}
      {onPress ? (
        <View style={styles.open}>
          <BrainCircuit size={theme.sizes.icon.sm} color={theme.colors.primary} />
          <AppText variant="label" color="primary" style={styles.openText}>
            View incident and AI analysis
          </AppText>
          <ChevronRight size={theme.sizes.icon.sm} color={theme.colors.primary} />
        </View>
      ) : null}
    </>
  );
  return onPress ? (
    <PressableCard
      onPress={onPress}
      accessibilityLabel={`${submission.title}. View incident and AI analysis.`}
    >
      {content}
    </PressableCard>
  ) : (
    <AppCard style={styles.card}>{content}</AppCard>
  );
}

export const SubmissionCard = memo(SubmissionCardComponent);

const styles = StyleSheet.create({
  card: {
    gap: theme.spacing.sm,
  },
  badges: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: theme.spacing.sm,
  },
  id: {
    marginLeft: 'auto',
  },
  open: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: theme.spacing.xs,
  },
  openText: {
    flex: 1,
  },
});
