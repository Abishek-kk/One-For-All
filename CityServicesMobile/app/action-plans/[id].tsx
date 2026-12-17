import { router, useLocalSearchParams } from 'expo-router';
import { BrainCircuit, CheckCheck, ClipboardList, Info, ShieldAlert } from 'lucide-react-native';
import { StyleSheet, View } from 'react-native';

import { PlanSequence } from '@/components/action-plans/PlanSequence';
import {
  AppearanceBadge,
  DepartmentTag,
  QueryView,
  SampleDataNotice,
  Section,
} from '@/components/common';
import { ScreenContainer } from '@/components/layout';
import { AppButton, AppText, Divider, InfoRow } from '@/components/ui';
import { planStatusAppearance } from '@/constants/statusAppearance';
import { useAcknowledgePlan, usePlan } from '@/hooks/queries';
import { useTechnician } from '@/hooks/useTechnician';
import { useTranslation } from '@/hooks/useTranslation';
import { theme } from '@/theme';
import type { PlanStatus, TechnicianPlanView } from '@/types/plans';
import { formatDateTime, formatTimeRange } from '@/utils/date';

/** Plans whose instructions are in force and can be acknowledged. */
const activeStatuses: PlanStatus[] = ['approved', 'under_execution', 'modified'];

const statusGuidance: Partial<Record<PlanStatus, string>> = {
  awaiting_approval:
    'This plan is awaiting approval by the city control room. Do not act on these instructions yet.',
  rejected: 'This plan was rejected. Do not act on these instructions.',
  modified:
    'This plan was changed after approval. Check your instructions again before continuing.',
  completed: 'This plan has been completed. It is shown for reference.',
};

export default function ActionPlanScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const plan = usePlan(id);

  return (
    <ScreenContainer scrollable edges={['bottom', 'left', 'right']} contentStyle={styles.content}>
      <QueryView query={plan} loadingMessage="Loading action plan…">
        {(data) => <PlanDetail plan={data} />}
      </QueryView>
    </ScreenContainer>
  );
}

function PlanDetail({ plan }: { plan: TechnicianPlanView }) {
  const technician = useTechnician();
  const { departmentName } = useTranslation();
  const acknowledge = useAcknowledgePlan(plan.id);
  const isActive = activeStatuses.includes(plan.status);
  const guidance = statusGuidance[plan.status];

  return (
    <>
      <View style={styles.summary}>
        <View style={styles.row}>
          <AppearanceBadge appearance={planStatusAppearance[plan.status]} />
          <AppText variant="caption" color="textMuted">
            {plan.id} · Version {plan.version}
          </AppText>
        </View>
        <AppText variant="title" accessibilityRole="header">
          {plan.title}
        </AppText>
        <AppText variant="label" color="textSecondary">
          Incident {plan.incidentId}: {plan.incidentTitle}
        </AppText>
      </View>
      <SampleDataNotice />

      {guidance ? (
        <View
          style={[
            styles.notice,
            plan.status === 'rejected' || plan.status === 'awaiting_approval'
              ? styles.noticeWarning
              : styles.noticeInfo,
          ]}
          accessibilityRole="alert"
        >
          <Info size={theme.sizes.icon.md} color={theme.colors.textPrimary} />
          <AppText variant="label" style={styles.flex}>
            {guidance}
          </AppText>
        </View>
      ) : null}

      <Section title={`Your Instructions · ${departmentName(technician.department)}`}>
        {plan.ownActions.length === 0 ? (
          <AppText variant="label" color="textMuted">
            No actions are assigned to your department in this plan.
          </AppText>
        ) : (
          plan.ownActions.map((action, index) => (
            <View key={`${action.department}-${index}`} style={styles.bullet}>
              <AppText variant="bodyStrong" color="primary" style={styles.number}>
                {index + 1}.
              </AppText>
              <AppText variant="body" style={styles.flex}>
                {action.description}
              </AppText>
            </View>
          ))
        )}
      </Section>

      <Section title="Coordinated Sequence">
        <PlanSequence steps={plan.sequence} />
      </Section>

      <Section title="Schedule">
        <InfoRow
          label="Window"
          value={formatTimeRange(plan.scheduleStart, plan.scheduleEnd)}
          stacked
        />
        <Divider />
        <View style={styles.departments}>
          <AppText variant="label" color="textSecondary">
            Departments involved
          </AppText>
          <View style={styles.row}>
            {plan.departments.map((department) => (
              <DepartmentTag
                key={department}
                department={department}
                highlighted={department === technician.department}
              />
            ))}
          </View>
        </View>
      </Section>

      {plan.safety.length > 0 ? (
        <Section title="Safety Requirements">
          {plan.safety.map((item) => (
            <View key={item} style={styles.bullet}>
              <ShieldAlert
                size={theme.sizes.icon.sm}
                color={theme.colors.error}
                style={styles.icon}
              />
              <AppText variant="label" style={styles.flex}>
                {item}
              </AppText>
            </View>
          ))}
        </Section>
      ) : null}

      {plan.alternatives.length > 0 ? (
        <Section title="Alternative Plans">
          {plan.alternatives.map((item) => (
            <AppText key={item} variant="label" color="textSecondary">
              • {item}
            </AppText>
          ))}
          <AppText variant="caption" color="textMuted">
            Used only if the control room switches plans.
          </AppText>
        </Section>
      ) : null}

      <Section title="Status History">
        {[...plan.history].reverse().map((change, index) => (
          <View key={`${change.status}-${change.at}`}>
            {index > 0 ? <Divider /> : null}
            <View style={styles.historyItem}>
              <View style={styles.row}>
                <AppearanceBadge appearance={planStatusAppearance[change.status]} />
                <AppText variant="caption" color="textMuted">
                  {formatDateTime(change.at)}
                </AppText>
              </View>
              {change.note ? (
                <AppText variant="label" color="textSecondary">
                  {change.note}
                </AppText>
              ) : null}
            </View>
          </View>
        ))}
      </Section>

      <View style={styles.links}>
        {plan.relatedTaskIds.map((taskId) => (
          <AppButton
            key={taskId}
            title={`Open My Task ${taskId}`}
            variant="outline"
            icon={ClipboardList}
            fullWidth
            onPress={() => router.push({ pathname: '/task-details/[id]', params: { id: taskId } })}
          />
        ))}
        {plan.analysisId ? (
          <AppButton
            title="View Impact Analysis (sample)"
            variant="ghost"
            icon={BrainCircuit}
            fullWidth
            onPress={() =>
              router.push({ pathname: '/analysis/[id]', params: { id: plan.analysisId ?? '' } })
            }
          />
        ) : null}
      </View>

      {isActive ? (
        <View style={styles.acknowledge}>
          {plan.acknowledged ? (
            <View style={styles.row} accessibilityRole="text">
              <CheckCheck size={theme.sizes.icon.md} color={theme.colors.success} />
              <AppText variant="bodyStrong" color="success">
                You have acknowledged these instructions.
              </AppText>
            </View>
          ) : (
            <>
              <AppButton
                title="Acknowledge Instructions"
                icon={CheckCheck}
                size="lg"
                fullWidth
                loading={acknowledge.isPending}
                onPress={() => acknowledge.mutate()}
              />
              <AppText variant="caption" color="textMuted">
                Confirms you have read your department&apos;s instructions. Plan approval is handled
                by the city control room.
              </AppText>
            </>
          )}
          {acknowledge.isError ? (
            <AppText variant="label" color="error" accessibilityRole="alert">
              {acknowledge.error.message || 'Could not record your acknowledgement. Try again.'}
            </AppText>
          ) : null}
        </View>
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
  summary: {
    gap: theme.spacing.sm,
  },
  row: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    gap: theme.spacing.sm,
  },
  notice: {
    flexDirection: 'row',
    gap: theme.spacing.md,
    padding: theme.spacing.lg,
    borderRadius: theme.radius.md,
  },
  noticeWarning: {
    backgroundColor: theme.colors.warningSubtle,
  },
  noticeInfo: {
    backgroundColor: theme.colors.primarySubtle,
  },
  bullet: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: theme.spacing.sm,
    paddingVertical: theme.spacing.xs,
  },
  number: {
    minWidth: 22,
  },
  icon: {
    marginTop: 2,
  },
  flex: {
    flex: 1,
  },
  departments: {
    gap: theme.spacing.sm,
    paddingVertical: theme.spacing.sm,
  },
  historyItem: {
    gap: theme.spacing.xs,
    paddingVertical: theme.spacing.sm,
  },
  links: {
    gap: theme.spacing.sm,
  },
  acknowledge: {
    gap: theme.spacing.sm,
  },
});
