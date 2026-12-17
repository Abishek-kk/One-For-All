import { router } from 'expo-router';
import { BrainCircuit } from 'lucide-react-native';
import { StyleSheet, View } from 'react-native';

import { AppearanceBadge, LoadingIndicator, SectionHeader } from '@/components/common';
import { AppButton, AppCard, AppText, Divider } from '@/components/ui';
import {
  analysisStateAppearance,
  confidenceAppearance,
  humanize,
  reviewAppearance,
  riskAppearance,
} from '@/constants/intelligence';
import { useIncidentAnalysis, useRequestAnalysis } from '@/hooks/queries';
import { ApiError } from '@/services/apiError';
import { theme } from '@/theme';

import { AnalysisStateNotice } from './AnalysisStateNotice';
import { DepartmentImpacts } from './DepartmentImpacts';
import { ImpactFlow } from './ImpactFlow';
import { IntelligenceUnavailable } from './IntelligenceUnavailable';
import { RecommendedActions } from './RecommendedActions';
import { SimulatedNotice } from './SimulatedNotice';
import { SourceBadge } from './SourceBadge';

const SUMMARY_IMPACTS = 3;
const SUMMARY_ACTIONS = 2;

function Label({ children }: { children: string }) {
  return (
    <AppText variant="label" color="textMuted">
      {children}
    </AppText>
  );
}

/** "AI Impact Analysis" section for an incident: status, understanding, risk, departments,
 * cascading impacts and recommendations in short form, with a link to the full analysis. */
export function AiImpactSummary({ incidentId }: { incidentId: string }) {
  const query = useIncidentAnalysis(incidentId);
  const request = useRequestAnalysis(incidentId);
  const requestError =
    request.error instanceof ApiError
      ? request.error.message
      : request.error
        ? 'The analysis could not be run. Try again.'
        : null;

  return (
    <View style={styles.section}>
      <SectionHeader title="AI Impact Analysis" />
      {query.isPending ? (
        <LoadingIndicator message="Loading AI analysis…" />
      ) : query.isError ? (
        <IntelligenceUnavailable error={query.error} onRetry={() => void query.refetch()} />
      ) : (
        <AppCard style={styles.card}>
          {query.data.simulated ? <SimulatedNotice /> : null}
          <View style={styles.badges}>
            <AppearanceBadge appearance={analysisStateAppearance[query.data.state]} />
            {query.data.analysis ? (
              <AppearanceBadge appearance={reviewAppearance[query.data.analysis.review.status]} />
            ) : null}
          </View>
          <AnalysisStateNotice
            view={query.data}
            onRequest={() => request.mutate()}
            requesting={request.isPending}
            requestError={requestError}
          />
          {query.data.analysis ? (
            <>
              <View style={styles.block}>
                <View style={styles.labelRow}>
                  <Label>AI incident understanding</Label>
                  <SourceBadge
                    source={
                      query.data.analysis.ai_interpretation.status === 'SIMULATED'
                        ? 'SIMULATED'
                        : query.data.analysis.ai_interpretation.result
                          ? 'AI'
                          : 'RULE'
                    }
                  />
                </View>
                <AppText variant="body">
                  {query.data.analysis.ai_interpretation.result?.detected_problem ??
                    `${humanize(query.data.analysis.detected_category)} (rule-based; no AI interpretation available).`}
                </AppText>
              </View>
              <View style={styles.block}>
                <Label>Risk and confidence</Label>
                <View style={styles.badges}>
                  <AppearanceBadge appearance={riskAppearance[query.data.analysis.risk_level]} />
                  <AppearanceBadge
                    appearance={confidenceAppearance[query.data.analysis.confidence_level]}
                  />
                </View>
              </View>
              <Divider />
              <View style={styles.block}>
                <Label>Affected departments</Label>
                <DepartmentImpacts analysis={query.data.analysis} compact />
              </View>
              <Divider />
              <View style={styles.block}>
                <Label>Cascading impacts</Label>
                <ImpactFlow analysis={query.data.analysis} limit={SUMMARY_IMPACTS} />
              </View>
              <Divider />
              <View style={styles.block}>
                <Label>Recommended actions</Label>
                <RecommendedActions analysis={query.data.analysis} limit={SUMMARY_ACTIONS} />
              </View>
            </>
          ) : null}
          <AppButton
            title="View Full AI Analysis"
            icon={BrainCircuit}
            fullWidth
            onPress={() => router.push({ pathname: '/analysis/[id]', params: { id: incidentId } })}
          />
        </AppCard>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  section: {
    gap: theme.spacing.sm,
  },
  card: {
    gap: theme.spacing.lg,
  },
  badges: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: theme.spacing.sm,
  },
  block: {
    gap: theme.spacing.sm,
  },
  labelRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
});
