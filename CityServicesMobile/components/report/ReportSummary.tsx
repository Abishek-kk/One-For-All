import { Fragment } from 'react';
import { Image, StyleSheet, View } from 'react-native';

import { AppCard, AppText, Divider } from '@/components/ui';
import { findCategoryLabel } from '@/constants/incidentCategories';
import {
  durationOptions,
  reportTypeOptions,
  severityAppearance,
  severityScale,
} from '@/constants/incidentOptions';
import { theme } from '@/theme';
import type { IncidentReport } from '@/types/incident';
import { formatCoordinates } from '@/utils/location';

export interface ReportSummaryProps {
  report: IncidentReport;
  photoUris: string[];
  location: { latitude: number; longitude: number; address: string | null } | null;
  workerId?: string;
}

/** Read-only overview of a report and its evidence. Used for review and confirmation. */
export function ReportSummary({ report, photoUris, location, workerId }: ReportSummaryProps) {
  const duration = durationOptions.find((option) => option.value === report.expectedDuration);

  const rows: { label: string; value: string }[] = [
    { label: 'Type', value: reportTypeOptions[report.reportType].label },
    { label: 'Department', value: report.department },
    { label: 'Category', value: findCategoryLabel(report.department, report.categoryId) },
    {
      label: severityScale[report.reportType].fieldLabel,
      value: severityAppearance[report.severity].label,
    },
    ...(duration ? [{ label: 'Expected Duration', value: duration.label }] : []),
    ...(location
      ? [
          {
            label: 'Location',
            value: location.address ?? formatCoordinates(location.latitude, location.longitude),
          },
        ]
      : []),
    ...(location?.address
      ? [{ label: 'Coordinates', value: formatCoordinates(location.latitude, location.longitude) }]
      : []),
    ...(workerId ? [{ label: 'Worker ID', value: workerId }] : []),
    { label: 'Photos', value: photoUris.length > 0 ? String(photoUris.length) : 'None' },
  ];

  return (
    <AppCard padding="none">
      <View style={styles.header}>
        <AppText variant="bodyStrong">{report.title}</AppText>
        <AppText variant="label" color="textSecondary" numberOfLines={4}>
          {report.description}
        </AppText>
      </View>

      {rows.map((row) => (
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

      {photoUris.length > 0 ? (
        <View style={styles.photos}>
          {photoUris.map((uri, index) => (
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
