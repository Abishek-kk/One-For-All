import { router, useLocalSearchParams } from 'expo-router';
import { ClipboardList } from 'lucide-react-native';
import { useCallback, useMemo } from 'react';
import { FlatList, RefreshControl, StyleSheet, View } from 'react-native';

import { EmptyState, QueryView, SampleDataNotice } from '@/components/common';
import { ScreenContainer } from '@/components/layout';
import { TaskCard } from '@/components/tasks/TaskCard';
import { AppText, FilterChips, type FilterOption } from '@/components/ui';
import { workStatusOrder } from '@/constants/workStatus';
import { useTasks } from '@/hooks/queries';
import { useTranslation } from '@/hooks/useTranslation';
import { theme } from '@/theme';
import type { WorkStatus } from '@/types/dashboard';
import type { Task } from '@/types/tasks';

type TaskFilter = 'all' | WorkStatus;

const isTaskFilter = (value: unknown): value is TaskFilter =>
  value === 'all' || workStatusOrder.includes(value as WorkStatus);

export default function TasksScreen() {
  const { t } = useTranslation();
  const params = useLocalSearchParams<{ filter?: string }>();
  // The filter lives in the URL so the dashboard can open a pre-filtered list.
  const filter: TaskFilter = isTaskFilter(params.filter) ? params.filter : 'all';
  const tasks = useTasks();

  const openTask = useCallback(
    (id: string) => router.push({ pathname: '/task-details/[id]', params: { id } }),
    [],
  );

  const options: FilterOption<TaskFilter>[] = useMemo(() => {
    const all = tasks.data ?? [];
    const countFor = (status: WorkStatus) => all.filter((task) => task.status === status).length;
    return [
      { value: 'all', label: t('status.all'), count: tasks.data ? all.length : undefined },
      ...workStatusOrder.map((status) => ({
        value: status,
        label: t(`status.${status}`),
        count: tasks.data ? countFor(status) : undefined,
      })),
    ];
  }, [tasks.data, t]);

  return (
    <ScreenContainer edges={['top', 'left', 'right']} padded={false}>
      <View style={styles.header}>
        <AppText variant="display" accessibilityRole="header">
          {t('tab.tasks')}
        </AppText>
        <FilterChips
          options={options}
          value={filter}
          onChange={(value) => router.setParams({ filter: value })}
          accessibilityLabel="Filter tasks by status"
        />
      </View>

      <QueryView query={tasks} loadingMessage="Loading your tasks…">
        {(items) => {
          const visible = sortTasks(
            filter === 'all' ? items : items.filter((task) => task.status === filter),
          );
          return (
            <FlatList
              data={visible}
              keyExtractor={(task) => task.id}
              renderItem={({ item }) => <TaskCard task={item} onPress={openTask} />}
              contentContainerStyle={styles.list}
              ItemSeparatorComponent={Separator}
              ListHeaderComponent={<SampleDataNotice />}
              ListHeaderComponentStyle={styles.listHeader}
              ListEmptyComponent={
                <EmptyState
                  icon={ClipboardList}
                  title={filter === 'all' ? 'No tasks assigned' : 'No tasks in this status'}
                  message={
                    filter === 'all'
                      ? 'Tasks assigned to you will appear here.'
                      : 'Try another filter to see your other tasks.'
                  }
                  actionLabel={filter === 'all' ? undefined : 'Show all tasks'}
                  onAction={
                    filter === 'all' ? undefined : () => router.setParams({ filter: 'all' })
                  }
                />
              }
              refreshControl={
                <RefreshControl
                  refreshing={tasks.isRefetching}
                  onRefresh={() => void tasks.refetch()}
                  tintColor={theme.colors.primary}
                  colors={[theme.colors.primary]}
                />
              }
            />
          );
        }}
      </QueryView>
    </ScreenContainer>
  );
}

/** Open work first (in progress, approved, pending), then completed; earliest due first. */
function sortTasks(tasks: Task[]): Task[] {
  const rank: Record<WorkStatus, number> = {
    in_progress: 0,
    approved: 1,
    pending: 2,
    completed: 3,
  };
  return [...tasks].sort(
    (a, b) =>
      rank[a.status] - rank[b.status] ||
      (a.status === 'completed' ? b.dueAt.localeCompare(a.dueAt) : a.dueAt.localeCompare(b.dueAt)),
  );
}

function Separator() {
  return <View style={styles.separator} />;
}

const styles = StyleSheet.create({
  header: {
    gap: theme.spacing.md,
    paddingTop: theme.spacing.xl,
    paddingBottom: theme.spacing.md,
    paddingHorizontal: theme.screenPadding,
  },
  list: {
    flexGrow: 1,
    paddingHorizontal: theme.screenPadding,
    paddingBottom: theme.spacing.xl,
  },
  listHeader: {
    marginBottom: theme.spacing.md,
  },
  separator: {
    height: theme.spacing.sm,
  },
});
