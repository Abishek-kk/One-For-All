import { router, useLocalSearchParams } from 'expo-router';
import { ArrowRight, BellOff } from 'lucide-react-native';
import { useEffect } from 'react';
import { StyleSheet, View } from 'react-native';

import { EmptyState, QueryView, SampleDataNotice } from '@/components/common';
import { ScreenContainer } from '@/components/layout';
import { notificationAppearance } from '@/components/notifications/notificationAppearance';
import { AppButton, AppText } from '@/components/ui';
import { useMarkNotificationRead, useNotifications } from '@/hooks/queries';
import { theme } from '@/theme';
import type { AppNotification } from '@/types/notifications';
import { formatDateTime } from '@/utils/date';
import { hrefForLink, linkLabel } from '@/utils/links';

export default function NotificationDetailScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const notifications = useNotifications();

  return (
    <ScreenContainer scrollable edges={['bottom', 'left', 'right']} contentStyle={styles.content}>
      <QueryView query={notifications} loadingMessage="Loading notification…">
        {(items) => {
          const notification = items.find((item) => item.id === id);
          return notification ? (
            <NotificationDetail notification={notification} />
          ) : (
            <EmptyState
              icon={BellOff}
              title="Notification not found"
              message="It may have been removed or belong to another account."
              actionLabel="Back"
              onAction={() => router.back()}
            />
          );
        }}
      </QueryView>
    </ScreenContainer>
  );
}

function NotificationDetail({ notification }: { notification: AppNotification }) {
  const appearance = notificationAppearance[notification.type];
  const Icon = appearance.icon;
  const { mutate: markRead } = useMarkNotificationRead();

  // Opening a notification marks it as read.
  useEffect(() => {
    if (!notification.read) markRead(notification.id);
  }, [notification.id, notification.read, markRead]);

  return (
    <>
      <View style={styles.header}>
        <View style={[styles.icon, { backgroundColor: theme.colors[appearance.background] }]}>
          <Icon size={theme.sizes.icon.lg} color={theme.colors[appearance.color]} />
        </View>
        <View style={styles.headerText}>
          <AppText variant="caption" color="textMuted">
            {appearance.label} · {formatDateTime(notification.createdAt)}
          </AppText>
          <AppText variant="title" accessibilityRole="header">
            {notification.title}
          </AppText>
        </View>
      </View>

      <AppText variant="bodyStrong">{notification.body}</AppText>
      <AppText variant="body" color="textSecondary">
        {notification.detail}
      </AppText>

      {notification.link ? (
        <AppButton
          title={linkLabel[notification.link.kind]}
          icon={ArrowRight}
          iconPosition="right"
          size="lg"
          fullWidth
          onPress={() => notification.link && router.push(hrefForLink(notification.link))}
        />
      ) : null}
      <SampleDataNotice />
    </>
  );
}

const ICON_TILE = 52;

const styles = StyleSheet.create({
  content: {
    gap: theme.spacing.lg,
    paddingTop: theme.spacing.xl,
    paddingBottom: theme.spacing.xxl,
  },
  header: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: theme.spacing.lg,
  },
  icon: {
    width: ICON_TILE,
    height: ICON_TILE,
    borderRadius: theme.radius.md,
    alignItems: 'center',
    justifyContent: 'center',
  },
  headerText: {
    flex: 1,
    gap: theme.spacing.xs,
  },
});
