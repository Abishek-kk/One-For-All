import { StyleSheet, View } from 'react-native';

import { AppText } from '@/components/ui';
import { theme } from '@/theme';
import type { IncidentAnalysis } from '@/types/intelligence';

import { BulletList } from './BulletList';
import { SourceBadge } from './SourceBadge';

export interface RecommendedActionsProps {
  analysis: IncidentAnalysis;
  limit?: number;
}

/** The server's recommended verification actions, each with its reason and evidence. */
export function RecommendedActions({ analysis, limit }: RecommendedActionsProps) {
  const actions = analysis.recommended_verification_actions;
  const shown = limit === undefined ? actions : actions.slice(0, limit);
  if (actions.length === 0) {
    return (
      <AppText variant="label" color="textSecondary">
        The analysis returned no recommended actions.
      </AppText>
    );
  }
  return (
    <View style={styles.list}>
      {shown.map((item, index) => (
        <View key={`${index}-${item.action}`} style={styles.item}>
          <View style={styles.header}>
            <AppText variant="caption" color="textMuted">
              {index + 1}.
            </AppText>
            <SourceBadge source={item.source} />
            {item.impact_id ? (
              <AppText variant="caption" color="textMuted">
                for {item.impact_id}
              </AppText>
            ) : null}
          </View>
          <AppText variant="bodyStrong">{item.action}</AppText>
          {item.reason ? (
            <AppText variant="label" color="textSecondary">
              Why: {item.reason}
            </AppText>
          ) : null}
          {item.evidence?.length ? <BulletList items={item.evidence} variant="caption" /> : null}
        </View>
      ))}
      {actions.length > shown.length ? (
        <AppText variant="label" color="primary">
          + {actions.length - shown.length} more in the full analysis
        </AppText>
      ) : null}
      <AppText variant="caption" color="textMuted">
        Recommendations only. Urban ATC has not carried out any of them; each needs a person to
        decide and act.
      </AppText>
    </View>
  );
}

const styles = StyleSheet.create({
  list: {
    gap: theme.spacing.md,
  },
  item: {
    gap: theme.spacing.xxs,
  },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: theme.spacing.sm,
  },
});
