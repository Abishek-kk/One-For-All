import { Image, StyleSheet, View } from 'react-native';

import { AppCard, AppText, Divider, InfoRow } from '@/components/ui';
import { findCategoryLabel } from '@/constants/categories';
import {
  durationOptions,
  reportTypeOptions,
  requirementOptions,
  severityAppearance,
  situationOptions,
} from '@/constants/incidentOptions';
import { theme } from '@/theme';
import type { Submission } from '@/types/reports';
import { formatDateTime } from '@/utils/date';
import { formatCoordinates } from '@/utils/location';

export interface ReportSummaryProps {
  submission: Submission;
}

const labelOf = <V extends string>(options: { value: V; label: string }[], value: V) =>
  options.find((option) => option.value === value)?.label ?? value;

/** Read-only overview of a submitted report and its evidence association. */
export function ReportSummary({ submission }: ReportSummaryProps) {
  const { evidence } = submission;
  const rows: { label: string; value: string }[] = [
    { label: 'Type', value: reportTypeOptions[submission.type].label },
    { label: 'Department', value: submission.department },
    { label: 'Category', value: findCategoryLabel(submission.department, submission.categoryId) },
  ];

  if (submission.type === 'incident') {
    rows.push(
      { label: 'Severity', value: severityAppearance[submission.severity].label },
      { label: 'Situation', value: labelOf(situationOptions, submission.situation) },
    );
  } else {
    rows.push(
      { label: 'Planned Start', value: formatDateTime(submission.plannedStart) },
      { label: 'Duration', value: labelOf(durationOptions, submission.expectedDuration) },
      { label: 'Work Location', value: submission.locationDescription },
    );
    if (submission.requirements.length > 0) {
      rows.push({
        label: 'Coordination',
        value: submission.requirements.map((r) => labelOf(requirementOptions, r)).join(', '),
      });
    }
  }

  if (evidence?.latitude != null && evidence.longitude != null) {
    rows.push({
      label: 'Location',
      value: formatCoordinates(evidence.latitude, evidence.longitude),
    });
    if (evidence.address) rows.push({ label: 'Address', value: evidence.address });
  }
  if (evidence) rows.push({ label: 'Worker ID', value: evidence.workerId });
  rows.push({
    label: 'Photos',
    value: submission.photoCount > 0 ? String(submission.photoCount) : 'None',
  });

  return (
    <AppCard padding="none">
      <View style={styles.header}>
        <AppText variant="bodyStrong">{submission.title}</AppText>
        <AppText variant="label" color="textSecondary" numberOfLines={4}>
          {submission.description}
        </AppText>
      </View>
      <Divider style={styles.divider} />
      <View style={styles.rows}>
        {rows.map((row) => (
          <InfoRow key={row.label} label={row.label} value={row.value} />
        ))}
      </View>
      {evidence && evidence.imageUrls.length > 0 ? (
        <View style={styles.photos}>
          {evidence.imageUrls.map((uri, index) => (
            <Image
              key={uri}
              source={{ uri }}
              style={styles.photo}
              accessibilityLabel={`Attached photo ${index + 1}`}
            />
          ))}
        </View>
      ) : null}
    </AppCard>
  );
}

const PHOTO_SIZE = 56;

const styles = StyleSheet.create({
  header: {
    gap: theme.spacing.xs,
    padding: theme.spacing.lg,
  },
  divider: {
    marginHorizontal: theme.spacing.lg,
  },
  rows: {
    paddingHorizontal: theme.spacing.lg,
    paddingVertical: theme.spacing.sm,
  },
  photos: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: theme.spacing.sm,
    paddingHorizontal: theme.spacing.lg,
    paddingBottom: theme.spacing.lg,
  },
  photo: {
    width: PHOTO_SIZE,
    height: PHOTO_SIZE,
    borderRadius: theme.radius.sm,
    backgroundColor: theme.colors.surfaceMuted,
  },
});
