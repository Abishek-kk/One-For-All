import { router, useLocalSearchParams } from 'expo-router';
import {
  CircleCheckBig,
  Hourglass,
  LifeBuoy,
  Play,
  TrendingUp,
  TriangleAlert,
  Workflow,
} from 'lucide-react-native';
import { StyleSheet, View } from 'react-native';

import {
  DepartmentTag,
  QueryView,
  SampleDataNotice,
  Section,
  SiteLocationCard,
  StatusBadge,
} from '@/components/common';
import { ScreenContainer } from '@/components/layout';
import { TaskUpdateTimeline } from '@/components/tasks/TaskUpdateTimeline';
import { AppButton, AppText, Badge, Divider, InfoRow } from '@/components/ui';
import { severityAppearance } from '@/constants/incidentOptions';
import { useStartTask, useTask } from '@/hooks/queries';
import { isServerConfigured } from '@/services/server/config';
import { theme } from '@/theme';
import type { Task } from '@/types/tasks';
import type { TaskUpdateMode } from '@/utils/schemas';
import { describeDue, formatDateTime } from '@/utils/date';

export default function TaskDetailScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const task = useTask(id);

  return (
    <ScreenContainer scrollable edges={['bottom', 'left', 'right']} contentStyle={styles.content}>
      <QueryView query={task} loadingMessage="Loading task…">
        {(data) => <TaskDetail task={data} />}
      </QueryView>
    </ScreenContainer>
  );
}

function TaskDetail({ task }: { task: Task }) {
  const startTask = useStartTask();
  const priority = severityAppearance[task.priority];
  const due = describeDue(task.dueAt);

  const openUpdate = (mode: TaskUpdateMode) =>
    router.push({ pathname: '/task-details/[id]/update', params: { id: task.id, mode } });

  return (
    <>
      <View style={styles.summary}>
        <View style={styles.row}>
          <StatusBadge status={task.status} />
          <Badge
            label={`${priority.label} priority`}
            color={priority.color}
            background={priority.subtleColor}
            dot={false}
          />
          {task.openObstacle ? (
            <Badge label="Obstacle reported" color="warning" background="warningSubtle" />
          ) : null}
          {task.assistanceRequested ? (
            <Badge label="Assistance requested" color="primary" background="primarySubtle" />
          ) : null}
        </View>
        <AppText variant="title" accessibilityRole="header">
          {task.title}
        </AppText>
        <AppText variant="body" color="textSecondary">
          {task.summary}
        </AppText>
        <AppText variant="caption" color="textMuted" selectable>
          {task.id}
        </AppText>
      </View>
      <SampleDataNotice />

      {task.status !== 'pending' ? <ProgressBar value={task.progress} /> : null}

      <TaskActions
        task={task}
        starting={startTask.isPending}
        onStart={() => startTask.mutate(task.id)}
        onUpdate={openUpdate}
      />
      {startTask.isError ? (
        <AppText variant="label" color="error" accessibilityRole="alert">
          {startTask.error.message || 'Could not start the task. Try again.'}
        </AppText>
      ) : null}

      <SiteLocationCard location={task.location} />

      <Section title="Instructions">
        {task.instructions.map((instruction, index) => (
          <View key={instruction} style={styles.bullet}>
            <AppText variant="bodyStrong" color="primary" style={styles.number}>
              {index + 1}.
            </AppText>
            <AppText variant="body" style={styles.flex}>
              {instruction}
            </AppText>
          </View>
        ))}
      </Section>

      <Section title="Details">
        <InfoRow label={task.status === 'completed' ? 'Was due' : 'Due'}>
          <AppText
            variant="label"
            color={due.overdue && task.status !== 'completed' ? 'error' : 'textPrimary'}
            style={styles.alignRight}
          >
            {task.status === 'completed' ? formatDateTime(task.dueAt) : due.label}
          </AppText>
        </InfoRow>
        <Divider />
        <InfoRow label="Department">
          <DepartmentTag department={task.department} />
        </InfoRow>
        <Divider />
        <InfoRow label="Assigned" value={formatDateTime(task.assignedAt)} />
      </Section>

      {task.planId && !isServerConfigured ? (
        <AppButton
          title="Related Action Plan"
          variant="outline"
          icon={Workflow}
          fullWidth
          onPress={() =>
            router.push({ pathname: '/action-plans/[id]', params: { id: task.planId ?? '' } })
          }
        />
      ) : null}

      <Section title="Updates">
        <TaskUpdateTimeline updates={task.updates} />
      </Section>
    </>
  );
}

interface TaskActionsProps {
  task: Task;
  starting: boolean;
  onStart: () => void;
  onUpdate: (mode: TaskUpdateMode) => void;
}

function TaskActions({ task, starting, onStart, onUpdate }: TaskActionsProps) {
  switch (task.status) {
    case 'pending':
      return (
        <View style={[styles.notice, styles.noticeWarning]} accessibilityRole="text">
          <Hourglass size={theme.sizes.icon.md} color={theme.colors.warning} />
          <AppText variant="label" style={styles.flex}>
            Awaiting approval. You can start this work once the control room approves it.
          </AppText>
        </View>
      );
    case 'approved':
      return (
        <AppButton
          title="Start Work"
          icon={Play}
          size="lg"
          fullWidth
          loading={starting}
          onPress={onStart}
        />
      );
    case 'in_progress':
      return (
        <View style={styles.actions}>
          <AppButton
            title="Update Progress"
            icon={TrendingUp}
            size="lg"
            fullWidth
            onPress={() => onUpdate('progress')}
          />
          <AppButton
            title="Report Obstacle"
            icon={TriangleAlert}
            variant="outline"
            fullWidth
            onPress={() => onUpdate('obstacle')}
          />
          <AppButton
            title="Request Assistance"
            icon={LifeBuoy}
            variant="outline"
            fullWidth
            onPress={() => onUpdate('assistance')}
          />
          <AppButton
            title="Mark Completed"
            icon={CircleCheckBig}
            variant="secondary"
            fullWidth
            onPress={() => onUpdate('completed')}
          />
        </View>
      );
    case 'completed':
      return (
        <View style={[styles.notice, styles.noticeSuccess]} accessibilityRole="text">
          <CircleCheckBig size={theme.sizes.icon.md} color={theme.colors.success} />
          <AppText variant="label" style={styles.flex}>
            Work completed. No further updates are needed.
          </AppText>
        </View>
      );
  }
}

function ProgressBar({ value }: { value: number }) {
  return (
    <View
      style={styles.progress}
      accessibilityRole="progressbar"
      accessibilityLabel="Work progress"
      accessibilityValue={{ min: 0, max: 100, now: value }}
    >
      <View style={styles.row}>
        <AppText variant="label" color="textSecondary" style={styles.flex}>
          Progress
        </AppText>
        <AppText variant="bodyStrong">{value}%</AppText>
      </View>
      <View style={styles.track}>
        <View style={[styles.fill, { width: `${Math.min(100, Math.max(0, value))}%` }]} />
      </View>
    </View>
  );
}

const TRACK_HEIGHT = 8;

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
  flex: {
    flex: 1,
  },
  alignRight: {
    textAlign: 'right',
  },
  actions: {
    gap: theme.spacing.sm,
  },
  notice: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: theme.spacing.md,
    padding: theme.spacing.lg,
    borderRadius: theme.radius.md,
  },
  noticeWarning: {
    backgroundColor: theme.colors.warningSubtle,
  },
  noticeSuccess: {
    backgroundColor: theme.colors.successSubtle,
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
  progress: {
    gap: theme.spacing.sm,
  },
  track: {
    height: TRACK_HEIGHT,
    borderRadius: TRACK_HEIGHT / 2,
    backgroundColor: theme.colors.surfaceMuted,
    overflow: 'hidden',
  },
  fill: {
    height: TRACK_HEIGHT,
    borderRadius: TRACK_HEIGHT / 2,
    backgroundColor: theme.colors.secondary,
  },
});
