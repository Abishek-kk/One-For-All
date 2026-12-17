import { Bell } from 'lucide-react-native';
import { Pressable, StyleSheet, View } from 'react-native';

import { Avatar } from '@/components/common';

import { AppText, IconButton } from '@/components/ui';
import { theme } from '@/theme';

export interface DashboardHeaderProps {
  greeting: string;
  name: string;
  department: string;
  photoUri: string | null;
  hasUnreadNotifications: boolean;
  onNotificationsPress: () => void;
  onProfilePress: () => void;
}

export function DashboardHeader({
  greeting,
  name,
  department,
  photoUri,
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
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Profile"
          onPress={onProfilePress}
          hitSlop={theme.spacing.xs}
          style={({ pressed }) => [styles.avatarButton, pressed && styles.pressed]}
        >
          <Avatar name={name} photoUri={photoUri} size={40} />
        </Pressable>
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
  avatarButton: {
    width: theme.sizes.touchTarget,
    height: theme.sizes.touchTarget,
    alignItems: 'center',
    justifyContent: 'center',
  },
  pressed: {
    opacity: 0.7,
  },
  actions: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: theme.spacing.xs,
  },
});
