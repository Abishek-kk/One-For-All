import { router } from 'expo-router';
import { ScanSearch } from 'lucide-react-native';
import { useCallback, useMemo, useState } from 'react';
import { FlatList, RefreshControl, StyleSheet, View } from 'react-native';

import { EmptyState, QueryView, SampleDataNotice } from '@/components/common';
import { ScreenContainer } from '@/components/layout';
import { FilterChips, type FilterOption } from '@/components/ui';
import { VerificationCard } from '@/components/verification/VerificationCard';
import { useVerifications } from '@/hooks/queries';
import { theme } from '@/theme';
import type { VerificationRequest } from '@/types/verification';

type VerificationFilter = 'pending' | 'completed' | 'all';

const matches = (request: VerificationRequest, filter: VerificationFilter) =>
  filter === 'all' || (filter === 'pending') === (request.status === 'pending');

const emptyCopy: Record<VerificationFilter, { title: string; message: string }> = {
  pending: {
    title: 'No pending requests',
    message:
      'When Urban ATC needs site conditions checked in your department, the request appears here.',
  },
  completed: { title: 'No completed requests', message: 'Requests you respond to are kept here.' },
  all: {
    title: 'No verification requests',
    message: 'Requests for your department will appear here.',
  },
};

export default function VerificationListScreen() {
  const verifications = useVerifications();
  const [filter, setFilter] = useState<VerificationFilter>('pending');

  const openRequest = useCallback(
    (id: string) => router.push({ pathname: '/verification/[id]', params: { id } }),
    [],
  );

  const options: FilterOption<VerificationFilter>[] = useMemo(() => {
    const items = verifications.data;
    const count = (value: VerificationFilter) =>
      items?.filter((item) => matches(item, value)).length;
    return [
      { value: 'pending', label: 'Pending', count: count('pending') },
      { value: 'completed', label: 'Completed', count: count('completed') },
      { value: 'all', label: 'All', count: count('all') },
    ];
  }, [verifications.data]);

  return (
    <ScreenContainer edges={['bottom', 'left', 'right']} padded={false}>
      <View style={styles.header}>
        <FilterChips
          options={options}
          value={filter}
          onChange={setFilter}
          accessibilityLabel="Filter verification requests"
        />
      </View>
      <QueryView query={verifications} loadingMessage="Loading verification requests…">
        {(items) => (
          <FlatList
            data={items.filter((item) => matches(item, filter))}
            keyExtractor={(item) => item.id}
            renderItem={({ item }) => <VerificationCard request={item} onPress={openRequest} />}
            contentContainerStyle={styles.list}
            ItemSeparatorComponent={Separator}
            ListHeaderComponent={<SampleDataNotice />}
            ListHeaderComponentStyle={styles.listHeader}
            ListEmptyComponent={
              <EmptyState
                icon={ScanSearch}
                title={emptyCopy[filter].title}
                message={emptyCopy[filter].message}
              />
            }
            refreshControl={
              <RefreshControl
                refreshing={verifications.isRefetching}
                onRefresh={() => void verifications.refetch()}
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
    paddingVertical: theme.spacing.md,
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
