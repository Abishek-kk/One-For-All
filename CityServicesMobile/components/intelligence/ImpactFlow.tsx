import { ArrowDown, TriangleAlert } from 'lucide-react-native';
import { Fragment } from 'react';
import { StyleSheet, View } from 'react-native';

import { AppearanceBadge } from '@/components/common';
import { AppText, Badge } from '@/components/ui';
import { departmentLabel, humanize, impactStatusAppearance } from '@/constants/intelligence';
import { theme } from '@/theme';
import type { CascadeImpact, IncidentAnalysis } from '@/types/intelligence';
import { allImpacts, formatDistance, impactSourceText } from '@/utils/intelligence';

export interface ImpactFlowProps {
  analysis: IncidentAnalysis;
  /** Show at most this many impacts (summaries); the rest are counted. */
  limit?: number;
}

function Connector({ label }: { label: string }) {
  return (
    <View style={styles.connector} accessibilityRole="text">
      <ArrowDown size={theme.sizes.icon.md} color={theme.colors.textMuted} />
      <AppText variant="caption" color="textMuted">
        {label}
      </AppText>
    </View>
  );
}

function ImpactNode({ impact }: { impact: CascadeImpact }) {
  const distance = formatDistance(impact.distance_meters);
  const details = [departmentLabel(impact.department), distance, impactSourceText[impact.source]]
    .filter(Boolean)
    .join(' · ');
  const confirmed = impact.status === 'CONFIRMED';
  return (
    <View style={[styles.node, !confirmed && styles.nodePossible]}>
      <View style={styles.nodeHeader}>
        <AppearanceBadge appearance={impactStatusAppearance[impact.status]} />
        {impact.entity?.simulated ? (
          <Badge
            label="Simulated data"
            color="textSecondary"
            background="surfaceMuted"
            dot={false}
          />
        ) : null}
        <AppText variant="caption" color="textMuted" style={styles.id}>
          {impact.impact_id}
        </AppText>
      </View>
      <AppText variant="bodyStrong">
        {impact.entity
          ? `${impact.entity.name} (${humanize(impact.entity.category)})`
          : impact.explanation}
      </AppText>
      <AppText variant="caption" color="textSecondary">
        {details}
      </AppText>
      {impact.entity ? (
        <AppText variant="label" color="textSecondary">
          {impact.explanation}
        </AppText>
      ) : null}
      {impact.path.length > 2 ? (
        <AppText variant="caption" color="textMuted">
          Chain: {impact.path.join(' → ')}
        </AppText>
      ) : null}
    </View>
  );
}

/** The incident and what it may affect, direct impacts first, then knock-on ones. Built only
 * from the impacts the server returned; possible and unverified links are labelled as such. */
export function ImpactFlow({ analysis, limit }: ImpactFlowProps) {
  const impacts = allImpacts(analysis);
  const shown = limit === undefined ? impacts : impacts.slice(0, limit);
  const direct = shown.filter((impact) => impact.order <= 1);
  const knockOn = shown.filter((impact) => impact.order > 1);
  const hidden = impacts.length - shown.length;

  return (
    <View style={styles.flow}>
      <View style={styles.origin}>
        <TriangleAlert size={theme.sizes.icon.md} color={theme.colors.onPrimary} />
        <View style={styles.originText}>
          <AppText variant="bodyStrong" color="textInverse">
            {analysis.detected_category === 'UNKNOWN'
              ? 'Reported incident'
              : humanize(analysis.detected_category)}
          </AppText>
          <AppText variant="caption" color="textInverse">
            {analysis.incident_number} · {departmentLabel(analysis.primary_department)}
          </AppText>
        </View>
      </View>

      {impacts.length === 0 ? (
        <AppText variant="label" color="textSecondary">
          No cascading impacts were identified from the infrastructure data available to the
          analysis. This does not rule them out: see Missing Information.
        </AppText>
      ) : null}

      {direct.length ? <Connector label="Direct impacts near the incident" /> : null}
      {direct.map((impact) => (
        <ImpactNode key={impact.impact_id} impact={impact} />
      ))}
      {knockOn.length ? <Connector label="Knock-on impacts (possible cascade)" /> : null}
      {knockOn.map((impact, index) => (
        <Fragment key={impact.impact_id}>
          {index > 0 && impact.order > knockOn[index - 1].order ? (
            <Connector label={`Order ${impact.order}`} />
          ) : null}
          <ImpactNode impact={impact} />
        </Fragment>
      ))}

      {hidden > 0 ? (
        <AppText variant="label" color="primary">
          + {hidden} more in the full analysis
        </AppText>
      ) : null}
      {impacts.length ? (
        <AppText variant="caption" color="textMuted">
          Possible, unverified and unknown links are not confirmed damage. They need checking on
          site.
        </AppText>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  flow: {
    gap: theme.spacing.sm,
  },
  origin: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: theme.spacing.md,
    padding: theme.spacing.md,
    borderRadius: theme.radius.md,
    backgroundColor: theme.colors.primary,
  },
  originText: {
    flex: 1,
  },
  connector: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: theme.spacing.sm,
    paddingLeft: theme.spacing.md,
  },
  node: {
    gap: theme.spacing.xxs,
    marginLeft: theme.spacing.lg,
    padding: theme.spacing.md,
    borderRadius: theme.radius.md,
    borderWidth: theme.sizes.borderWidth,
    borderColor: theme.colors.borderStrong,
    backgroundColor: theme.colors.surface,
  },
  nodePossible: {
    borderStyle: 'dashed',
  },
  nodeHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    flexWrap: 'wrap',
    gap: theme.spacing.sm,
  },
  id: {
    marginLeft: 'auto',
  },
});
