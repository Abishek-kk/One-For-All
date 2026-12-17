import { router } from 'expo-router';
import { BellOff, CheckCheck } from 'lucide-react-native';
import { useCallback } from 'react';
import { FlatList, RefreshControl, StyleSheet, View } from 'react-native';

import { EmptyState, QueryView } from '@/components/common';
import { ScreenContainer } from '@/components/layout';
import { NotificationRow } from '@/components/notifications/NotificationRow';
import { AppButton, AppText } from '@/components/ui';
import { useMarkAllNotificationsRead, useNotifications } from '@/hooks/queries';
import { useTranslation } from '@/hooks/useTranslation';
import { theme } from '@/theme';

export default function NotificationsScreen() {
  const { t } = useTranslation();
  const notifications = useNotifications();
  const markAllRead = useMarkAllNotificationsRead();
  const unreadCount = notifications.data?.filter((item) => !item.read).length ?? 0;

  const openNotification = useCallback(
    (id: string) => router.push({ pathname: '/notification-details/[id]', params: { id } }),
    [],
  );

  return (
    <ScreenContainer edges={['top', 'left', 'right']} padded={false}>
      <View style={styles.header}>
        <View style={styles.titleBlock}>
          <AppText variant="display" accessibilityRole="header">
            {t('tab.notifications')}
          </AppText>
          <AppText variant="label" color="textSecondary">
            {unreadCount > 0 ? `${unreadCount} unread` : 'You are all caught up.'}
          </AppText>
        </View>
        {unreadCount > 0 ? (
          <AppButton
            title="Mark all read"
            variant="ghost"
            size="sm"
            icon={CheckCheck}
            loading={markAllRead.isPending}
            onPress={() => markAllRead.mutate()}
          />
        ) : null}
      </View>

      {markAllRead.isError ? (
        <AppText variant="label" color="error" style={styles.error} accessibilityRole="alert">
          Could not update notifications. Try again.
        </AppText>
      ) : null}

      <QueryView query={notifications} loadingMessage="Loading notifications…">
        {(items) => (
          <FlatList
            data={items}
            keyExtractor={(item) => item.id}
            renderItem={({ item }) => (
              <NotificationRow notification={item} onPress={openNotification} />
            )}
            contentContainerStyle={styles.list}
            ItemSeparatorComponent={Separator}
            ListEmptyComponent={
              <EmptyState
                icon={BellOff}
                title="No notifications"
                message="Task assignments, plan updates and verification requests will appear here."
              />
            }
            refreshControl={
              <RefreshControl
                refreshing={notifications.isRefetching}
                onRefresh={() => void notifications.refetch()}
                tintColor={theme.colors.primary}
                colors={[theme.colors.primary]}
              />
            }
          />
        )}
      </QueryView>
    </ScreenContainer>
  );
}

function Separator() {
  return <View style={styles.separator} />;
}

const styles = StyleSheet.create({
  header: {
    flexDirection: 'row',
    alignItems: 'flex-end',
    justifyContent: 'space-between',
    gap: theme.spacing.md,
    paddingTop: theme.spacing.xl,
    paddingBottom: theme.spacing.lg,
    paddingHorizontal: theme.screenPadding,
  },
  titleBlock: {
    flex: 1,
    gap: theme.spacing.xs,
  },
  error: {
    paddingHorizontal: theme.screenPadding,
    paddingBottom: theme.spacing.sm,
  },
  list: {
    flexGrow: 1,
    paddingHorizontal: theme.screenPadding,
    paddingBottom: theme.spacing.xl,
  },
  separator: {
    height: theme.spacing.sm,
  },
});
