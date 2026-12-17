import { Bell, UserRound } from 'lucide-react-native';
import { StyleSheet, View } from 'react-native';

import { AppText, IconButton } from '@/components/ui';
import { theme } from '@/theme';

export interface DashboardHeaderProps {
  greeting: string;
  name: string;
  department: string;
  hasUnreadNotifications: boolean;
  onNotificationsPress: () => void;
  onProfilePress: () => void;
}

export function DashboardHeader({
  greeting,
  name,
  department,
  hasUnreadNotifications,
  onNotificationsPress,
  onProfilePress,
}: DashboardHeaderProps) {
  return (
    <View style={styles.container}>
      <View style={styles.identity}>
        <AppText variant="label" color="textMuted">
          {greeting}
        </AppText>
        <AppText variant="title" numberOfLines={1} accessibilityRole="header">
          {name}
        </AppText>
        <AppText variant="label" color="textSecondary" numberOfLines={1}>
          {department}
        </AppText>
      </View>

      <View style={styles.actions}>
        <IconButton
          icon={Bell}
          accessibilityLabel={
            hasUnreadNotifications ? 'Notifications, unread items' : 'Notifications'
          }
          showBadge={hasUnreadNotifications}
          onPress={onNotificationsPress}
        />
        <IconButton
          icon={UserRound}
          variant="tinted"
          color="primary"
          accessibilityLabel="Profile"
          onPress={onProfilePress}
        />
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: theme.spacing.md,
    paddingHorizontal: theme.screenPadding,
    paddingTop: theme.spacing.md,
    paddingBottom: theme.spacing.lg,
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: theme.colors.border,
  },
  identity: {
    flex: 1,
    gap: theme.spacing.xxs,
  },
  actions: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: theme.spacing.xs,
  },
});
