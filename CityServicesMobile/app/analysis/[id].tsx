import { useLocalSearchParams } from 'expo-router';
import { RefreshCw, Scale } from 'lucide-react-native';
import { RefreshControl, StyleSheet, View } from 'react-native';

import { AppearanceBadge, QueryView, Section } from '@/components/common';
import {
  AiUnderstanding,
  AnalysisStateNotice,
  CoordinatedDecision,
  DepartmentImpacts,
  ImpactFlow,
  IncidentOverview,
  MissingInformation,
  RecommendedActions,
  RiskAssessmentCard,
  SimulatedNotice,
} from '@/components/intelligence';
import { ScreenContainer } from '@/components/layout';
import { AppButton, AppText, Badge } from '@/components/ui';
import { analysisStateAppearance, reviewAppearance } from '@/constants/intelligence';
import { useIncidentAnalysis, useRequestAnalysis } from '@/hooks/queries';
import { ApiError } from '@/services/apiError';
import { theme } from '@/theme';
import type { IncidentAnalysisView } from '@/types/intelligence';
import { formatDateTime } from '@/utils/date';

/** Urban ATC's AI analysis of one incident, as stored on the server. `id` is the incident ID
 * on the server. */
export default function AiAnalysisScreen() {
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
      <QueryView query={query} loadingMessage="Loading AI analysis…">
        {(view) => <AnalysisDetail incidentId={id} view={view} />}
      </QueryView>
    </ScreenContainer>
  );
}

function AnalysisDetail({ incidentId, view }: { incidentId: string; view: IncidentAnalysisView }) {
  const request = useRequestAnalysis(incidentId);
  const analysis = view.analysis;
  const requestError =
    request.error instanceof ApiError
      ? request.error.message
      : request.error
        ? 'The analysis could not be run. Try again.'
        : null;

  return (
    <>
      <View style={styles.heading}>
        <AppText variant="title" accessibilityRole="header">
          Urban ATC AI Analysis
        </AppText>
        <View style={styles.badges}>
          <AppearanceBadge appearance={analysisStateAppearance[view.state]} />
          {analysis ? (
            <AppearanceBadge appearance={reviewAppearance[analysis.review.status]} />
          ) : null}
          {analysis?.analysis_status === 'COMPLETED_WITHOUT_AI' ? (
            <Badge label="Rule-based only" color="warning" background="warningSubtle" />
          ) : null}
        </View>
        {analysis ? (
          <AppText variant="caption" color="textMuted">
            Analysed {formatDateTime(analysis.created_at)},{' '}
            {analysis.requested_by
              ? 'requested by an administrator'
              : 'automatically after submission'}
            . Model: {analysis.model_name}.
          </AppText>
        ) : null}
      </View>

      {view.simulated ? <SimulatedNotice /> : null}

      <AnalysisStateNotice
        view={view}
        onRequest={() => request.mutate()}
        requesting={request.isPending}
        requestError={requestError}
      />

      <Section title="Incident Overview">
        <IncidentOverview incident={view.incident} />
      </Section>

      {view.decision ? (
        <Section title="Coordinated Decision">
          <CoordinatedDecision decision={view.decision} />
        </Section>
      ) : null}

      {analysis ? (
        <>
          <View style={styles.advisory}>
            <Scale size={theme.sizes.icon.md} color={theme.colors.primary} />
            <AppText variant="label" color="textSecondary" style={styles.flex}>
              Decision support only. {analysis.explanation} Nothing has been actioned automatically.
            </AppText>
          </View>

          <Section title="AI Understanding">
            <AiUnderstanding analysis={analysis} />
          </Section>
          <Section title="Affected Departments">
            <DepartmentImpacts analysis={analysis} />
          </Section>
          <Section title="Cascading Impact Analysis">
            <ImpactFlow analysis={analysis} />
          </Section>
          <Section title="Risk Assessment">
            <RiskAssessmentCard analysis={analysis} />
          </Section>
          <Section title="Recommended Actions">
            <RecommendedActions analysis={analysis} />
          </Section>
          <Section title="Missing Information">
            <MissingInformation analysis={analysis} />
          </Section>
          <Section title="Evidence Considered">
            {analysis.evidence.map((item, index) => (
              <View key={`${index}-${item.detail}`} style={styles.evidence}>
                <AppText variant="caption" color="textMuted">
                  {item.type.replace(/_/g, ' ')}
                  {item.source ? ` · ${item.source}` : ''}
                </AppText>
                <AppText variant="label" color="textSecondary">
                  {item.detail}
                </AppText>
              </View>
            ))}
          </Section>

          {view.can_request_analysis ? (
            <View style={styles.rerun}>
              <AppButton
                title="Run New Analysis"
                icon={RefreshCw}
                variant="outline"
                fullWidth
                loading={request.isPending}
                onPress={() => request.mutate()}
              />
              {requestError ? (
                <AppText variant="label" color="error" accessibilityRole="alert">
                  {requestError}
                </AppText>
              ) : null}
            </View>
          ) : null}
        </>
      ) : null}
    </>
  );
}

const styles = StyleSheet.create({
  content: {
    gap: theme.spacing.xl,
    paddingTop: theme.spacing.lg,
    paddingBottom: theme.spacing.xxl,
  },
  heading: {
    gap: theme.spacing.sm,
  },
  badges: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: theme.spacing.sm,
  },
  advisory: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: theme.spacing.sm,
    padding: theme.spacing.md,
    borderRadius: theme.radius.md,
    backgroundColor: theme.colors.primarySubtle,
  },
  flex: {
    flex: 1,
  },
  evidence: {
    gap: theme.spacing.xxs,
    paddingVertical: theme.spacing.xs,
  },
  rerun: {
    gap: theme.spacing.sm,
  },
});
