import { memo } from 'react';
import { StyleSheet, View } from 'react-native';

import { AppearanceBadge } from '@/components/common';
import { AppCard, AppText } from '@/components/ui';
import { reportTypeOptions } from '@/constants/incidentOptions';
import { submissionStatusAppearance } from '@/constants/statusAppearance';
import { theme } from '@/theme';
import type { Submission } from '@/types/reports';
import { formatDateTime } from '@/utils/date';

export interface SubmissionCardProps {
  submission: Submission;
}

function SubmissionCardComponent({ submission }: SubmissionCardProps) {
  return (
    <AppCard style={styles.card}>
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
    </AppCard>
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
});
