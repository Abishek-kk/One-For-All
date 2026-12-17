import { router } from 'expo-router';
import { Workflow } from 'lucide-react-native';
import { useCallback, useMemo, useState } from 'react';
import { FlatList, RefreshControl, StyleSheet, View } from 'react-native';

import { PlanCard } from '@/components/action-plans/PlanCard';
import { EmptyState, QueryView, SampleDataNotice } from '@/components/common';
import { ScreenContainer } from '@/components/layout';
import { AppText, FilterChips, type FilterOption } from '@/components/ui';
import { usePlans } from '@/hooks/queries';
import { useTechnician } from '@/hooks/useTechnician';
import { useTranslation } from '@/hooks/useTranslation';
import { theme } from '@/theme';
import type { PlanStatus, TechnicianPlanView } from '@/types/plans';

type PlanFilter = 'active' | 'awaiting' | 'closed' | 'all';

const filterStatuses: Record<Exclude<PlanFilter, 'all'>, PlanStatus[]> = {
  active: ['under_execution', 'approved', 'modified'],
  awaiting: ['awaiting_approval'],
  closed: ['completed', 'rejected'],
};

const matches = (plan: TechnicianPlanView, filter: PlanFilter) =>
  filter === 'all' || filterStatuses[filter].includes(plan.status);

export default function ActionPlansScreen() {
  const technician = useTechnician();
  const { departmentName } = useTranslation();
  const plans = usePlans();
  const [filter, setFilter] = useState<PlanFilter>('active');

  const openPlan = useCallback(
    (id: string) => router.push({ pathname: '/action-plans/[id]', params: { id } }),
    [],
  );

  const options: FilterOption<PlanFilter>[] = useMemo(() => {
    const count = (value: PlanFilter) => plans.data?.filter((plan) => matches(plan, value)).length;
    return [
      { value: 'active', label: 'Active', count: count('active') },
      { value: 'awaiting', label: 'Awaiting Approval', count: count('awaiting') },
      { value: 'closed', label: 'Closed', count: count('closed') },
      { value: 'all', label: 'All', count: count('all') },
    ];
  }, [plans.data]);

  return (
    <ScreenContainer edges={['bottom', 'left', 'right']} padded={false}>
      <View style={styles.header}>
        <AppText variant="label" color="textSecondary">
          Coordinated plans involving {departmentName(technician.department)}. You see your
          department&apos;s instructions in full; other departments&apos; steps are summarised.
        </AppText>
        <FilterChips
          options={options}
          value={filter}
          onChange={setFilter}
          accessibilityLabel="Filter action plans"
        />
      </View>
      <QueryView query={plans} loadingMessage="Loading action plans…">
        {(items) => (
          <FlatList
            data={items.filter((plan) => matches(plan, filter))}
            keyExtractor={(plan) => plan.id}
            renderItem={({ item }) => (
              <PlanCard plan={item} ownDepartment={technician.department} onPress={openPlan} />
            )}
            contentContainerStyle={styles.list}
            ItemSeparatorComponent={Separator}
            ListHeaderComponent={<SampleDataNotice />}
            ListHeaderComponentStyle={styles.listHeader}
            ListEmptyComponent={
              <EmptyState
                icon={Workflow}
                title="No plans here"
                message="Action plans that involve your department will appear here."
              />
            }
            refreshControl={
              <RefreshControl
                refreshing={plans.isRefetching}
                onRefresh={() => void plans.refetch()}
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
    gap: theme.spacing.md,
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
