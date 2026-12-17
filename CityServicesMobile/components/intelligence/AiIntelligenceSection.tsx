import type { UseQueryResult } from '@tanstack/react-query';
import { router } from 'expo-router';
import { BrainCircuit, ChevronRight } from 'lucide-react-native';
import { StyleSheet, View } from 'react-native';

import { AppearanceBadge, LoadingIndicator, SectionHeader } from '@/components/common';
import { AppCard, AppText, PressableCard } from '@/components/ui';
import {
  analysisStateAppearance,
  departmentLabel,
  reviewAppearance,
  riskAppearance,
  serverDepartmentCodes,
} from '@/constants/intelligence';
import { theme } from '@/theme';
import type { RecentAnalysisItem } from '@/types/intelligence';
import { formatRelativeTime } from '@/utils/date';

import { IntelligenceUnavailable } from './IntelligenceUnavailable';
import { SimulatedNotice } from './SimulatedNotice';

export interface AiIntelligenceSectionProps {
  query: UseQueryResult<RecentAnalysisItem[]>;
}

function statusText(item: RecentAnalysisItem): string {
  if (item.state === 'PENDING') return 'Analysing now';
  const parts = [
    item.simulated
      ? 'Simulated'
      : item.analysis_status === 'COMPLETED_WITHOUT_AI'
        ? 'Rule-based only'
        : 'AI + rules',
  ];
  if (item.review_status) parts.push(reviewAppearance[item.review_status].label);
  return parts.join(' · ');
}

function AnalysisRow({ item }: { item: RecentAnalysisItem }) {
  const count = item.affected_departments.length;
  return (
    <PressableCard
      accessibilityLabel={`${item.title}. ${item.risk_level ? riskAppearance[item.risk_level].label : 'Analysing'}. Open full AI analysis.`}
      onPress={() => router.push({ pathname: '/analysis/[id]', params: { id: item.incident_id } })}
      accent={item.requires_immediate_human_review === true}
      style={styles.row}
    >
      <View style={styles.rowText}>
        <View style={styles.badges}>
          <AppearanceBadge
            appearance={
              item.risk_level ? riskAppearance[item.risk_level] : analysisStateAppearance.PENDING
            }
          />
          <AppText variant="caption" color="textMuted" style={styles.number}>
            {item.incident_number}
          </AppText>
        </View>
        <AppText variant="bodyStrong" numberOfLines={2}>
          {item.title}
        </AppText>
        <AppText variant="label" color="textSecondary">
          {item.state === 'PENDING'
            ? departmentLabel(item.department)
            : `${count} of ${serverDepartmentCodes.length} departments possibly affected`}
        </AppText>
        <AppText variant="caption" color="textMuted">
          {statusText(item)} · {formatRelativeTime(item.updated_at)}
        </AppText>
      </View>
      <ChevronRight size={theme.sizes.icon.md} color={theme.colors.textMuted} />
    </PressableCard>
  );
}

/** Dashboard section: the latest Urban ATC analyses the user can see, from the server. */
export function AiIntelligenceSection({ query }: AiIntelligenceSectionProps) {
  return (
    <View style={styles.section}>
      <SectionHeader title="Urban ATC AI Intelligence" />
      {query.isPending ? (
        <LoadingIndicator message="Loading AI analyses…" />
      ) : query.isError ? (
        <IntelligenceUnavailable error={query.error} onRetry={() => void query.refetch()} />
      ) : query.data.length === 0 ? (
        <AppCard variant="flat" style={styles.empty}>
          <BrainCircuit size={theme.sizes.icon.lg} color={theme.colors.textMuted} />
          <AppText variant="bodyStrong">No analysed incidents yet</AppText>
          <AppText variant="label" color="textSecondary">
            When an incident is reported, Urban ATC analyses it automatically and the result appears
            here.
          </AppText>
        </AppCard>
      ) : (
        <View style={styles.list}>
          {query.data.some((item) => item.simulated) ? <SimulatedNotice /> : null}
          {query.data.map((item) => (
            <AnalysisRow key={item.incident_id} item={item} />
          ))}
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  section: {
    gap: theme.spacing.sm,
  },
  list: {
    gap: theme.spacing.sm,
  },
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: theme.spacing.md,
  },
  rowText: {
    flex: 1,
    gap: theme.spacing.xxs,
  },
  badges: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: theme.spacing.sm,
  },
  number: {
    marginLeft: 'auto',
  },
  empty: {
    alignItems: 'flex-start',
    gap: theme.spacing.xs,
  },
});
