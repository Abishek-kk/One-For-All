import { router } from 'expo-router';
import { History } from 'lucide-react-native';
import { useCallback, useMemo, useState } from 'react';
import { FlatList, RefreshControl, StyleSheet, View } from 'react-native';

import { EmptyState, QueryView, SampleDataNotice } from '@/components/common';
import { historyKindAppearance, HistoryRow } from '@/components/history/HistoryRow';
import { ScreenContainer } from '@/components/layout';
import { SubmissionCard } from '@/components/report';
import { FilterChips, type FilterOption } from '@/components/ui';
import { useHistory, useSubmissions } from '@/hooks/queries';
import { theme } from '@/theme';
import type { HistoryCategory, HistoryEvent } from '@/types/history';
import { hrefForLink } from '@/utils/links';

type HistoryFilter = 'all' | HistoryCategory;

const filterLabels: Record<HistoryFilter, string> = {
  all: 'All',
  reports: 'Reports',
  tasks: 'Tasks',
  verifications: 'Verifications',
  plans: 'Plans',
};

const matches = (event: HistoryEvent, filter: HistoryFilter) =>
  filter === 'all' || historyKindAppearance[event.kind].category === filter;

export default function HistoryScreen() {
  const history = useHistory();
  const submissions = useSubmissions();
  const [filter, setFilter] = useState<HistoryFilter>('all');

  const openEvent = useCallback((event: HistoryEvent) => {
    if (event.link && event.link.kind !== 'history') router.push(hrefForLink(event.link));
  }, []);

  const options: FilterOption<HistoryFilter>[] = useMemo(
    () =>
      (Object.keys(filterLabels) as HistoryFilter[]).map((value) => ({
        value,
        label: filterLabels[value],
        count:
          value === 'reports'
            ? submissions.data?.length
            : history.data?.filter((event) => matches(event, value)).length,
      })),
    [history.data, submissions.data],
  );

  return (
    <ScreenContainer edges={['bottom', 'left', 'right']} padded={false}>
      <View style={styles.header}>
        <FilterChips
          options={options}
          value={filter}
          onChange={setFilter}
          accessibilityLabel="Filter work history"
        />
      </View>
      {filter === 'reports' ? (
        // Reports show their review status, so list the submissions themselves.
        <QueryView query={submissions} loadingMessage="Loading your reports…">
          {(items) => (
            <FlatList
              data={items}
              keyExtractor={(item) => item.id}
              renderItem={({ item }) => <SubmissionCard submission={item} />}
              contentContainerStyle={styles.list}
              ItemSeparatorComponent={Separator}
              ListHeaderComponent={<SampleDataNotice />}
              ListHeaderComponentStyle={styles.listHeader}
              ListEmptyComponent={
                <EmptyState
                  icon={History}
                  title="No reports yet"
                  message="Reports you submit are listed here with their review status."
                />
              }
              refreshControl={
                <RefreshControl
                  refreshing={submissions.isRefetching}
                  onRefresh={() => void submissions.refetch()}
                  tintColor={theme.colors.primary}
                  colors={[theme.colors.primary]}
                />
              }
            />
          )}
        </QueryView>
      ) : (
        <QueryView query={history} loadingMessage="Loading your work history…">
          {(events) => (
            <FlatList
              data={events.filter((event) => matches(event, filter))}
              keyExtractor={(event) => event.id}
              renderItem={({ item }) => <HistoryRow event={item} onPress={openEvent} />}
              contentContainerStyle={styles.list}
              ListHeaderComponent={<SampleDataNotice />}
              ListHeaderComponentStyle={styles.listHeader}
              ListEmptyComponent={
                <EmptyState
                  icon={History}
                  title="Nothing here yet"
                  message="Reports, task updates, verifications and plan acknowledgements are recorded here."
                />
              }
              refreshControl={
                <RefreshControl
                  refreshing={history.isRefetching}
                  onRefresh={() => void history.refetch()}
                  tintColor={theme.colors.primary}
                  colors={[theme.colors.primary]}
                />
              }
            />
          )}
        </QueryView>
      )}
    </ScreenContainer>
  );
}

function Separator() {
  return <View style={styles.separator} />;
}

const styles = StyleSheet.create({
  header: {
    paddingVertical: theme.spacing.md,
    paddingHorizontal: theme.screenPadding,
  },
  list: {
    flexGrow: 1,
    paddingHorizontal: theme.screenPadding,
    paddingBottom: theme.spacing.xl,
  },
  listHeader: {
    marginBottom: theme.spacing.sm,
  },
  separator: {
    height: theme.spacing.sm,
  },
});
