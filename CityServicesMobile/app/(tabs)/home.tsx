import { router } from 'expo-router';
import {
  ClipboardList,
  History,
  ScanSearch,
  TriangleAlert,
  Workflow,
  CalendarPlus,
} from 'lucide-react-native';
import { useCallback, useMemo } from 'react';
import { RefreshControl, StyleSheet } from 'react-native';

import { QueryView, SampleDataNotice } from '@/components/common';
import {
  DashboardHeader,
  PendingVerifications,
  QuickActions,
  RecentActivity,
  UrbanAlerts,
  WorkSummary,
  type QuickAction,
} from '@/components/dashboard';
import { AiIntelligenceSection } from '@/components/intelligence';
import { ScreenContainer } from '@/components/layout';
import { useDashboardSummary, useRecentAnalyses } from '@/hooks/queries';
import { useTechnician } from '@/hooks/useTechnician';
import { useTranslation } from '@/hooks/useTranslation';
import { useAppStore } from '@/store/appStore';
import { theme } from '@/theme';
import type { UrbanAlert, WorkStatus } from '@/types/dashboard';
import type { HistoryEvent } from '@/types/history';
import { getGreeting } from '@/utils/date';
import { hrefForLink } from '@/utils/links';

const greetingKey = {
  'Good Morning': 'greeting.morning',
  'Good Afternoon': 'greeting.afternoon',
  'Good Evening': 'greeting.evening',
} as const;

export default function HomeScreen() {
  const technician = useTechnician();
  const photoUri = useAppStore((state) => state.profilePhotoUri);
  const { t, departmentName } = useTranslation();
  const summary = useDashboardSummary();
  const recentAnalyses = useRecentAnalyses();

  const quickActions: QuickAction[] = useMemo(
    () => [
      {
        key: 'incident',
        label: t('quick.reportIncident'),
        icon: TriangleAlert,
        primary: true,
        onPress: () => router.push('/incidents/new'),
      },
      {
        key: 'planned',
        label: t('quick.plannedWork'),
        icon: CalendarPlus,
        onPress: () => router.push('/planned-work/new'),
      },
      {
        key: 'tasks',
        label: t('tab.tasks'),
        icon: ClipboardList,
        onPress: () => router.navigate('/tasks'),
      },
      {
        key: 'verify',
        label: t('quick.verification'),
        icon: ScanSearch,
        onPress: () => router.push('/verification'),
      },
      {
        key: 'plans',
        label: t('quick.actionPlans'),
        icon: Workflow,
        onPress: () => router.push('/action-plans'),
      },
      {
        key: 'history',
        label: t('quick.workHistory'),
        icon: History,
        onPress: () => router.push('/history'),
      },
    ],
    [t],
  );

  const statusLabels: Record<WorkStatus, string> = {
    pending: t('status.pending'),
    approved: t('status.approved'),
    in_progress: t('status.in_progress'),
    completed: t('status.completed'),
  };

  const openAlert = useCallback((alert: UrbanAlert) => {
    if (alert.link) router.push(hrefForLink(alert.link));
  }, []);
  const openHistoryEvent = useCallback((event: HistoryEvent) => {
    if (event.link) router.push(hrefForLink(event.link));
  }, []);

  return (
    <ScreenContainer
      scrollable
      edges={['top', 'left', 'right']}
      refreshControl={
        <RefreshControl
          refreshing={summary.isRefetching}
          onRefresh={() => {
            void summary.refetch();
            void recentAnalyses.refetch();
          }}
          tintColor={theme.colors.primary}
          colors={[theme.colors.primary]}
        />
      }
      header={
        <DashboardHeader
          greeting={t(greetingKey[getGreeting() as keyof typeof greetingKey])}
          name={technician.name}
          department={departmentName(technician.department)}
          photoUri={photoUri}
          hasUnreadNotifications={(summary.data?.unreadNotifications ?? 0) > 0}
          onNotificationsPress={() => router.navigate('/notifications')}
          onProfilePress={() => router.navigate('/profile')}
        />
      }
      contentStyle={styles.content}
    >
      <AiIntelligenceSection query={recentAnalyses} />
      <SampleDataNotice />
      <QueryView query={summary} loadingMessage="Loading your dashboard…">
        {(data) => (
          <>
            <WorkSummary
              title={t('home.workSummary')}
              counts={data.counts}
              labels={statusLabels}
              onSelect={(status) =>
                router.navigate({ pathname: '/tasks', params: { filter: status } })
              }
            />
            <UrbanAlerts title={t('home.alerts')} alerts={data.alerts} onOpen={openAlert} />
            <QuickActions title={t('home.quickAccess')} actions={quickActions} />
            <PendingVerifications
              title={t('home.verifications')}
              viewAllLabel={t('action.viewAll')}
              requests={data.pendingVerifications}
              total={data.pendingVerificationCount}
              onOpen={(id) => router.push({ pathname: '/verification/[id]', params: { id } })}
              onViewAll={() => router.push('/verification')}
            />
            <RecentActivity
              title={t('home.recentActivity')}
              viewAllLabel={t('action.viewAll')}
              items={data.recentActivity}
              onViewAll={() => router.push('/history')}
              onOpen={openHistoryEvent}
            />
          </>
        )}
      </QueryView>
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
