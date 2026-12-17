import { memo } from 'react';
import { StyleSheet, View } from 'react-native';

import { AppText, PressableCard } from '@/components/ui';
import { theme } from '@/theme';
import type { AppNotification } from '@/types/notifications';
import { formatRelativeTime } from '@/utils/date';

import { notificationAppearance } from './notificationAppearance';

export interface NotificationRowProps {
  notification: AppNotification;
  onPress: (notificationId: string) => void;
}

function NotificationRowComponent({ notification, onPress }: NotificationRowProps) {
  const appearance = notificationAppearance[notification.type];
  const Icon = appearance.icon;
  const unread = !notification.read;

  return (
    <PressableCard
      onPress={() => onPress(notification.id)}
      accent={unread}
      accessibilityLabel={`${unread ? 'Unread. ' : ''}${notification.title}. ${notification.body}`}
      accessibilityHint="Opens the notification"
      style={styles.card}
    >
      <View style={[styles.icon, { backgroundColor: theme.colors[appearance.background] }]}>
        <Icon size={theme.sizes.icon.md} color={theme.colors[appearance.color]} />
      </View>
      <View style={styles.body}>
        <View style={styles.titleRow}>
          <AppText variant={unread ? 'bodyStrong' : 'body'} numberOfLines={1} style={styles.title}>
            {notification.title}
          </AppText>
          {unread ? <View style={styles.unreadDot} /> : null}
        </View>
        <AppText variant="label" color="textSecondary" numberOfLines={2}>
          {notification.body}
        </AppText>
        <AppText variant="caption" color="textMuted">
          {appearance.label} · {formatRelativeTime(notification.createdAt)}
        </AppText>
      </View>
    </PressableCard>
  );
}

export const NotificationRow = memo(NotificationRowComponent);

const ICON = 40;
const DOT = 8;

const styles = StyleSheet.create({
  card: {
    flexDirection: 'row',
    gap: theme.spacing.md,
  },
  icon: {
    width: ICON,
    height: ICON,
    borderRadius: theme.radius.md,
    alignItems: 'center',
    justifyContent: 'center',
  },
  body: {
    flex: 1,
    gap: theme.spacing.xxs,
  },
  titleRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: theme.spacing.sm,
  },
  title: {
    flex: 1,
  },
  unreadDot: {
    width: DOT,
    height: DOT,
    borderRadius: DOT / 2,
    backgroundColor: theme.colors.primary,
  },
});
