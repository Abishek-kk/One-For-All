import { StyleSheet, View } from 'react-native';

import { AppearanceBadge } from '@/components/common';
import { AppText, Badge } from '@/components/ui';
import {
  confidenceAppearance,
  departmentLabel,
  humanize,
  riskAppearance,
} from '@/constants/intelligence';
import { theme, type ColorToken } from '@/theme';
import type { ActionOwner, ActionPriority, AgentDecision } from '@/types/intelligence';
import { formatDateTime } from '@/utils/date';

import { BulletList } from './BulletList';
import { SourceBadge } from './SourceBadge';

const roleText = {
  PRIMARY: 'Leads',
  COORDINATING: 'Coordinates',
  VERIFY_ONLY: 'Confirms data only',
} as const;

const priorityBadge: Record<ActionPriority, { color: ColorToken; background: ColorToken }> = {
  IMMEDIATE: { color: 'error', background: 'errorSubtle' },
  HIGH: { color: 'warning', background: 'warningSubtle' },
  MEDIUM: { color: 'primary', background: 'primarySubtle' },
  LOW: { color: 'textSecondary', background: 'surfaceMuted' },
};

function ownerLabel(owner: ActionOwner): string {
  return owner === 'CENTRAL_COORDINATION' ? 'Central coordination' : departmentLabel(owner);
}

/** The central agent's coordinated decision for the incident (UrbanATCDecisionAgent): who
 * leads, who coordinates, what is recommended and why, conflicts, risk and uncertainty.
 * Everything is a recommendation awaiting administrator review; nothing has been executed. */
export function CoordinatedDecision({ decision }: { decision: AgentDecision }) {
  const ai = decision.ai_explanation;
  return (
    <View style={styles.container}>
      <View style={styles.badges}>
        <AppearanceBadge appearance={riskAppearance[decision.risk_level]} />
        <AppearanceBadge appearance={confidenceAppearance[decision.confidence_level]} />
        {decision.immediate_review_required ? (
          <Badge label="Immediate review" color="error" background="errorSubtle" />
        ) : null}
        <Badge label="Not executed" color="textSecondary" background="surfaceMuted" />
      </View>
      <AppText variant="label" color="textSecondary">
        {decision.summary}
      </AppText>
      <AppText variant="caption" color="textMuted">
        Generated {formatDateTime(decision.generated_at)}. Review:{' '}
        {humanize(decision.review.status)}.
      </AppText>

      <View style={styles.block}>
        <AppText variant="bodyStrong">Departments</AppText>
        {decision.involved_departments.map((d) => (
          <View key={d.department} style={styles.item}>
            <AppText variant="label">
              {departmentLabel(d.department)} · {roleText[d.role]}
            </AppText>
            <AppText variant="caption" color="textMuted">
              {d.reason}
            </AppText>
          </View>
        ))}
      </View>

      <View style={styles.block}>
        <AppText variant="bodyStrong">Recommended actions</AppText>
        {decision.recommended_actions.map((a) => (
          <View key={a.action_id} style={styles.item}>
            <View style={styles.header}>
              <AppText variant="caption" color="textMuted">
                {a.action_id}
              </AppText>
              <Badge label={humanize(a.priority)} {...priorityBadge[a.priority]} />
              <AppText variant="caption" color="textMuted">
                {ownerLabel(a.department)}
              </AppText>
            </View>
            <AppText variant="bodyStrong">{a.action}</AppText>
            <AppText variant="label" color="textSecondary">
              Why: {a.reason}
            </AppText>
            {ai.action_rationales[a.action_id] ? (
              <View style={styles.header}>
                <SourceBadge source="AI" />
                <AppText variant="caption" color="textSecondary" style={styles.flex}>
                  {ai.action_rationales[a.action_id]}
                </AppText>
              </View>
            ) : null}
            {a.depends_on.length ? (
              <AppText variant="caption" color="textMuted">
                After: {a.depends_on.join(', ')}
              </AppText>
            ) : null}
            {a.verification_requirement ? (
              <AppText variant="caption" color="textMuted">
                Verification: {a.verification_requirement}
              </AppText>
            ) : null}
            {a.supporting_evidence.length ? (
              <BulletList items={a.supporting_evidence.slice(0, 3)} variant="caption" />
            ) : null}
          </View>
        ))}
      </View>

      {decision.conflicts.length ? (
        <View style={styles.block}>
          <AppText variant="bodyStrong">Conflicts between departments</AppText>
          {decision.conflicts.map((c) => {
            const chosen = c.options.find((o) => o.option_id === c.recommended_option_id);
            return (
              <View key={c.conflict_id} style={styles.item}>
                <AppText variant="label">{c.description}</AppText>
                <AppText variant="caption" color="textSecondary">
                  {c.reason}
                </AppText>
                {chosen ? (
                  <AppText variant="label" color="primary">
                    Suggested: {chosen.description}
                  </AppText>
                ) : null}
                <AppText variant="caption" color="textMuted">
                  {c.resolution_explanation}
                </AppText>
              </View>
            );
          })}
        </View>
      ) : null}

      <View style={styles.block}>
        <AppText variant="bodyStrong">Risk and data reliability</AppText>
        <AppText variant="caption" color="textSecondary">
          {decision.risk_explanation}
        </AppText>
        <AppText variant="caption" color="textSecondary">
          {decision.data_reliability.explanation} {decision.confidence_explanation}
        </AppText>
      </View>

      {decision.missing_information.length ? (
        <View style={styles.block}>
          <AppText variant="bodyStrong">Uncertainty and missing information</AppText>
          {decision.missing_information.map((m, index) => (
            <View key={`${index}-${m.item}`} style={styles.header}>
              <AppText variant="caption" color="textSecondary" style={styles.flex}>
                {humanize(m.kind)}: {m.item}
              </AppText>
              <SourceBadge source={m.source} />
            </View>
          ))}
        </View>
      ) : null}

      {ai.summary ? (
        <View style={styles.block}>
          <View style={styles.header}>
            <AppText variant="bodyStrong">AI explanation</AppText>
            <SourceBadge source="AI" />
          </View>
          <AppText variant="label" color="textSecondary">
            {ai.summary}
          </AppText>
          {ai.cautions.length ? <BulletList items={ai.cautions} variant="caption" /> : null}
          <AppText variant="caption" color="textMuted">
            {ai.label}
          </AppText>
        </View>
      ) : null}

      <AppText variant="caption" color="textMuted">
        Recommendations only. Urban ATC has not carried out any of them; an administrator must
        review and decide.
      </AppText>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    gap: theme.spacing.md,
  },
  badges: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: theme.spacing.sm,
  },
  block: {
    gap: theme.spacing.sm,
  },
  item: {
    gap: theme.spacing.xxs,
    paddingVertical: theme.spacing.xs,
  },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: theme.spacing.sm,
  },
  flex: {
    flex: 1,
  },
});
