import { StyleSheet, View } from 'react-native';

import { SectionHeader } from '@/components/common';
import { VerificationCard } from '@/components/verification/VerificationCard';
import { AppCard, AppText } from '@/components/ui';
import { theme } from '@/theme';
import type { VerificationRequest } from '@/types/verification';

export interface PendingVerificationsProps {
  title: string;
  viewAllLabel: string;
  requests: VerificationRequest[];
  total: number;
  onOpen: (requestId: string) => void;
  onViewAll: () => void;
}

export function PendingVerifications({
  title,
  viewAllLabel,
  requests,
  total,
  onOpen,
  onViewAll,
}: PendingVerificationsProps) {
  return (
    <View style={styles.section}>
      <SectionHeader
        title={`${title} (${total})`}
        actionLabel={viewAllLabel}
        onActionPress={onViewAll}
      />
      {requests.length === 0 ? (
        <AppCard>
          <AppText variant="label" color="textMuted" align="center">
            No verification requests waiting for you.
          </AppText>
        </AppCard>
      ) : (
        <View style={styles.list}>
          {requests.map((request) => (
            <VerificationCard key={request.id} request={request} onPress={onOpen} />
          ))}
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  section: {
    gap: theme.spacing.sm,
  },
  list: {
    gap: theme.spacing.sm,
  },
});
