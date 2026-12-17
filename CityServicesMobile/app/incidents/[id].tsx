import { useLocalSearchParams } from 'expo-router';
import { RefreshControl, StyleSheet } from 'react-native';

import { QueryView, Section } from '@/components/common';
import { AiImpactSummary, IncidentOverview } from '@/components/intelligence';
import { ScreenContainer } from '@/components/layout';
import { useIncidentAnalysis } from '@/hooks/queries';
import { theme } from '@/theme';

/** An incident reported to the Urban ATC server, with its AI impact analysis. `id` is the
 * incident ID on the server. */
export default function IncidentDetailsScreen() {
  const { id = '' } = useLocalSearchParams<{ id: string }>();
  const query = useIncidentAnalysis(id);

  return (
    <ScreenContainer
      scrollable
      edges={['bottom', 'left', 'right']}
      contentStyle={styles.content}
      refreshControl={
        <RefreshControl
          refreshing={query.isRefetching && query.data?.state !== 'PENDING'}
          onRefresh={() => void query.refetch()}
          tintColor={theme.colors.primary}
          colors={[theme.colors.primary]}
        />
      }
    >
      <QueryView query={query} loadingMessage="Loading incident…">
        {(view) => (
          <>
            <Section title="Incident Details">
              <IncidentOverview incident={view.incident} />
            </Section>
            <AiImpactSummary incidentId={id} />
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
    paddingBottom: theme.spacing.xxl,
  },
});
