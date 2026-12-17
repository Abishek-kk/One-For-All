import { StyleSheet, View } from 'react-native';

import { AppText } from '@/components/ui';
import { theme } from '@/theme';
import type { CapturedLocation, EvidencePhoto } from '@/types/evidence';
import type { IncidentReport } from '@/types/incident';

import { ReportSummary } from './ReportSummary';

export interface ReportReviewProps {
  report: IncidentReport;
  photos: EvidencePhoto[];
  location: CapturedLocation;
  workerId: string;
}

export function ReportReview({ report, photos, location, workerId }: ReportReviewProps) {
  return (
    <View style={styles.container}>
      <AppText variant="body" color="textSecondary">
        Check the details below. Go back to make changes before submitting.
      </AppText>
      <ReportSummary
        report={report}
        photoUris={photos.map((photo) => photo.uri)}
        location={location}
        workerId={workerId}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    gap: theme.spacing.lg,
  },
});
