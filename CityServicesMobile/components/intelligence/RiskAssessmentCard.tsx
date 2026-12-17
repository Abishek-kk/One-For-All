import { ShieldAlert } from 'lucide-react-native';
import { StyleSheet, View } from 'react-native';

import { AppearanceBadge } from '@/components/common';
import { AppText, Divider } from '@/components/ui';
import { confidenceAppearance, riskAppearance } from '@/constants/intelligence';
import { theme } from '@/theme';
import type { IncidentAnalysis } from '@/types/intelligence';

import { BulletList } from './BulletList';
import { SourceBadge } from './SourceBadge';

/** Rule-based risk level and heuristic confidence, with the reasons behind both. */
export function RiskAssessmentCard({ analysis }: { analysis: IncidentAnalysis }) {
  const { risk, confidence } = analysis;
  const score = Math.max(0, Math.min(1, analysis.heuristic_confidence_score));
  return (
    <View style={styles.container}>
      <View style={styles.badges}>
        <AppearanceBadge appearance={riskAppearance[analysis.risk_level]} />
        <AppearanceBadge appearance={confidenceAppearance[analysis.confidence_level]} />
        <SourceBadge source="RULE" />
      </View>

      {analysis.requires_immediate_human_review ? (
        <View style={styles.flag} accessibilityRole="alert">
          <ShieldAlert size={theme.sizes.icon.md} color={theme.colors.error} />
          <AppText variant="label" color="error" style={styles.flex}>
            Flagged for immediate human review.
          </AppText>
        </View>
      ) : null}

      <View style={styles.score}>
        <View style={styles.scoreRow}>
          <AppText variant="label" color="textMuted" style={styles.flex}>
            Heuristic confidence score
          </AppText>
          <AppText variant="bodyStrong">{score.toFixed(2)}</AppText>
        </View>
        <View
          style={styles.track}
          accessibilityLabel={`Heuristic confidence score ${score.toFixed(2)} of 1`}
        >
          <View style={[styles.fill, { width: `${Math.round(score * 100)}%` }]} />
        </View>
        <AppText variant="caption" color="textMuted">
          {confidence.score_label}. A prototype heuristic, not a calibrated probability.
        </AppText>
      </View>

      <View style={styles.block}>
        <AppText variant="label" color="textMuted">
          Why this risk level ({risk.points} rule points)
        </AppText>
        <AppText variant="body">{risk.explanation}</AppText>
        {risk.breakdown.length ? (
          <BulletList items={risk.breakdown.map((p) => `+${p.points} ${p.detail}`)} />
        ) : null}
        {risk.floors_applied.length ? <BulletList items={risk.floors_applied} /> : null}
      </View>

      {confidence.reasons.length ? (
        <View style={styles.block}>
          <AppText variant="label" color="textMuted">
            Confidence reasons
          </AppText>
          <BulletList items={confidence.reasons} />
        </View>
      ) : null}

      <Divider />
      <AppText variant="caption" color="textMuted">
        {risk.note}
      </AppText>
    </View>
  );
}

const TRACK_HEIGHT = 8;

const styles = StyleSheet.create({
  container: {
    gap: theme.spacing.md,
  },
  badges: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: theme.spacing.sm,
  },
  flag: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: theme.spacing.sm,
    padding: theme.spacing.sm,
    borderRadius: theme.radius.sm,
    backgroundColor: theme.colors.errorSubtle,
  },
  flex: {
    flex: 1,
  },
  score: {
    gap: theme.spacing.xs,
  },
  scoreRow: {
    flexDirection: 'row',
    alignItems: 'center',
  },
  track: {
    height: TRACK_HEIGHT,
    borderRadius: TRACK_HEIGHT / 2,
    backgroundColor: theme.colors.surfaceMuted,
    overflow: 'hidden',
  },
  fill: {
    height: TRACK_HEIGHT,
    backgroundColor: theme.colors.primary,
  },
  block: {
    gap: theme.spacing.xs,
  },
});
