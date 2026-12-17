import type { ReactNode } from 'react';
import { StyleSheet, View } from 'react-native';

import { AppText, Divider } from '@/components/ui';
import {
  aiStatusText,
  categorySourceText,
  departmentLabel,
  humanize,
} from '@/constants/intelligence';
import { theme } from '@/theme';
import type { IncidentAnalysis } from '@/types/intelligence';

import { BulletList } from './BulletList';
import { SourceBadge } from './SourceBadge';

function Field({
  label,
  source,
  children,
}: {
  label: string;
  source?: 'AI' | 'RULE' | 'SIMULATED';
  children: ReactNode;
}) {
  return (
    <View style={styles.field}>
      <View style={styles.fieldLabel}>
        <AppText variant="label" color="textMuted" style={styles.flex}>
          {label}
        </AppText>
        {source ? <SourceBadge source={source} /> : null}
      </View>
      {children}
    </View>
  );
}

/** What the incident is understood to be: Gemini's reading of the report beside the
 * rule-based classification, each labelled with its source. */
export function AiUnderstanding({ analysis }: { analysis: IncidentAnalysis }) {
  const ai = analysis.ai_interpretation;
  const result = ai.result;
  const aiSource = ai.status === 'SIMULATED' ? 'SIMULATED' : 'AI';
  const extracted = [
    ...(result?.keywords.length ? [`Keywords: ${result.keywords.join(', ')}`] : []),
    ...(result?.mentioned_affected_services.length
      ? [`Services mentioned: ${result.mentioned_affected_services.join(', ')}`]
      : []),
  ];
  const ruleKeywords = analysis.classification.matched_keywords;
  return (
    <View style={styles.container}>
      <View style={[styles.aiStatus, !result && styles.aiStatusMissing]}>
        <AppText variant="caption" color={result ? 'secondary' : 'warning'}>
          {aiStatusText[ai.status]}
          {ai.model_name && result ? ` Model: ${ai.model_name}.` : ''}
          {!result && ai.error ? ` (${ai.error})` : ''}
        </AppText>
      </View>

      <Field label="What happened?" source={result ? aiSource : undefined}>
        <AppText variant="body">
          {result?.detected_problem || 'No AI interpretation is available for this analysis.'}
        </AppText>
      </Field>

      <Field
        label="Detected incident category"
        source={analysis.category_source === 'AI' ? aiSource : 'RULE'}
      >
        <AppText variant="bodyStrong">
          {analysis.detected_category === 'UNKNOWN'
            ? 'Not determined'
            : humanize(analysis.detected_category)}
        </AppText>
        <AppText variant="caption" color="textMuted">
          {categorySourceText[analysis.category_source] ?? analysis.category_source}
          {result && result.incident_category !== 'UNKNOWN'
            ? ` · AI reading: ${humanize(result.incident_category)}`
            : ''}
        </AppText>
      </Field>

      <Field label="Primary affected department" source="RULE">
        <AppText variant="bodyStrong">{departmentLabel(analysis.primary_department)}</AppText>
      </Field>

      <Field label="Possible consequences" source={result ? aiSource : undefined}>
        {result?.potential_consequences.length ? (
          <BulletList items={result.potential_consequences} variant="body" color="textPrimary" />
        ) : (
          <AppText variant="label" color="textMuted">
            {result ? 'The AI listed no consequences.' : 'Not available without the AI step.'}
          </AppText>
        )}
      </Field>

      <Field label="Important extracted information">
        {extracted.length ? (
          <View style={styles.subList}>
            <SourceBadge source={aiSource} />
            <BulletList items={extracted} />
          </View>
        ) : null}
        {ruleKeywords.length ? (
          <View style={styles.subList}>
            <SourceBadge source="RULE" />
            <BulletList items={[`Matched keywords: ${ruleKeywords.join(', ')}`]} />
          </View>
        ) : null}
        {!extracted.length && !ruleKeywords.length ? (
          <AppText variant="label" color="textMuted">
            Nothing specific was extracted from the report.
          </AppText>
        ) : null}
      </Field>

      {ai.notes.length ? (
        <Field label="Where the AI and the rules differ">
          <BulletList items={ai.notes} />
        </Field>
      ) : null}

      <Divider />
      <AppText variant="caption" color="textMuted">
        {ai.label}
      </AppText>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    gap: theme.spacing.md,
  },
  aiStatus: {
    padding: theme.spacing.sm,
    borderRadius: theme.radius.sm,
    backgroundColor: theme.colors.secondarySubtle,
  },
  aiStatusMissing: {
    backgroundColor: theme.colors.warningSubtle,
  },
  field: {
    gap: theme.spacing.xxs,
  },
  fieldLabel: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: theme.spacing.sm,
  },
  flex: {
    flex: 1,
  },
  subList: {
    gap: theme.spacing.xxs,
    marginTop: theme.spacing.xxs,
  },
});
