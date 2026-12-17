import { router } from 'expo-router';
import { Bell, ClipboardList, History, TriangleAlert } from 'lucide-react-native';
import { Alert, StyleSheet } from 'react-native';

import {
  DashboardHeader,
  QuickActions,
  RecentActivity,
  WorkSummary,
  type QuickAction,
} from '@/components/dashboard';
import { ScreenContainer } from '@/components/layout';
import {
  mockRecentActivity,
  mockTechnician,
  mockUnreadNotificationCount,
  mockWorkSummary,
} from '@/services/mock/dashboardData';
import { theme } from '@/theme';
import { getGreeting } from '@/utils/date';

const showWorkHistoryComingSoon = () =>
  Alert.alert('Work History', 'Work history will be available in an upcoming update.');

const quickActions: QuickAction[] = [
  {
    key: 'report',
    label: 'Report an Incident',
    icon: TriangleAlert,
    primary: true,
    onPress: () => router.navigate('/report'),
  },
  {
    key: 'tasks',
    label: 'My Tasks',
    icon: ClipboardList,
    onPress: () => router.navigate('/tasks'),
  },
  {
    key: 'history',
    label: 'Work History',
    icon: History,
    comingSoon: true,
    onPress: showWorkHistoryComingSoon,
  },
  {
    key: 'notifications',
    label: 'Notifications',
    icon: Bell,
    onPress: () => router.navigate('/notifications'),
  },
];

export default function HomeScreen() {
  return (
    <ScreenContainer
      scrollable
      edges={['top', 'left', 'right']}
      header={
        <DashboardHeader
          greeting={getGreeting()}
          name={mockTechnician.name}
          department={mockTechnician.department}
          hasUnreadNotifications={mockUnreadNotificationCount > 0}
          onNotificationsPress={() => router.navigate('/notifications')}
          onProfilePress={() => router.navigate('/profile')}
        />
      }
      contentStyle={styles.content}
    >
      <WorkSummary counts={mockWorkSummary} />
      <QuickActions actions={quickActions} />
      <RecentActivity items={mockRecentActivity} onViewAll={showWorkHistoryComingSoon} />
    </ScreenContainer>
  );
}

const styles = StyleSheet.create({
  content: {
    gap: theme.spacing.xl,
    paddingTop: theme.spacing.lg,
    paddingBottom: theme.spacing.xl,
  },
});
