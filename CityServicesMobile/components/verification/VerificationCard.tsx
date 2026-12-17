import { CalendarClock, MapPin } from 'lucide-react-native';
import { memo } from 'react';
import { StyleSheet, View } from 'react-native';

import { AppearanceBadge } from '@/components/common';
import { AppText, Badge, PressableCard } from '@/components/ui';
import { severityAppearance } from '@/constants/incidentOptions';
import { verificationStatusAppearance } from '@/constants/statusAppearance';
import { theme } from '@/theme';
import type { VerificationRequest } from '@/types/verification';
import { formatRelativeTime } from '@/utils/date';

export interface VerificationCardProps {
  request: VerificationRequest;
  onPress: (requestId: string) => void;
}

function VerificationCardComponent({ request, onPress }: VerificationCardProps) {
  const priority = severityAppearance[request.priority];
  const pending = request.status === 'pending';
  return (
    <PressableCard
      onPress={() => onPress(request.id)}
      accent={pending}
      accessibilityLabel={`Verification ${request.id}: ${request.infoToVerify}. ${verificationStatusAppearance[request.status].label}.`}
      accessibilityHint="Opens the verification request"
    >
      <View style={styles.badges}>
        <AppearanceBadge appearance={verificationStatusAppearance[request.status]} />
        {pending ? (
          <Badge
            label={`${priority.label} priority`}
            color={priority.color}
            background={priority.subtleColor}
            dot={false}
          />
        ) : null}
        <AppText variant="caption" color="textMuted" style={styles.id}>
          {request.id}
        </AppText>
      </View>
      <AppText variant="bodyStrong">{request.infoToVerify}</AppText>
      <View style={styles.meta}>
        <MapPin size={theme.sizes.icon.sm} color={theme.colors.textMuted} />
        <AppText variant="label" color="textSecondary" numberOfLines={1} style={styles.metaText}>
          {request.location.label}
        </AppText>
      </View>
      <View style={styles.meta}>
        <CalendarClock size={theme.sizes.icon.sm} color={theme.colors.textMuted} />
        <AppText variant="label" color="textSecondary" style={styles.metaText}>
          Requested {formatRelativeTime(request.requestedAt).toLowerCase()}
        </AppText>
      </View>
    </PressableCard>
  );
}

export const VerificationCard = memo(VerificationCardComponent);

const styles = StyleSheet.create({
  badges: {
    flexDirection: 'row',
    alignItems: 'center',
    flexWrap: 'wrap',
    gap: theme.spacing.sm,
  },
  id: {
    marginLeft: 'auto',
  },
  meta: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: theme.spacing.xs + theme.spacing.xxs,
  },
  metaText: {
    flex: 1,
  },
});
