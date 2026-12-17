import { AlertTriangle, Clock, LifeBuoy, MapPin } from 'lucide-react-native';
import { memo } from 'react';
import { StyleSheet, View } from 'react-native';

import { StatusBadge } from '@/components/common';
import { AppText, Badge, PressableCard } from '@/components/ui';
import { severityAppearance } from '@/constants/incidentOptions';
import { theme } from '@/theme';
import type { Task } from '@/types/tasks';
import { describeDue } from '@/utils/date';

export interface TaskCardProps {
  task: Task;
  onPress: (taskId: string) => void;
}

function TaskCardComponent({ task, onPress }: TaskCardProps) {
  const due = describeDue(task.dueAt);
  const isOpen = task.status !== 'completed';
  const priority = severityAppearance[task.priority];

  return (
    <PressableCard
      onPress={() => onPress(task.id)}
      accessibilityLabel={`${task.title}. ${task.status.replace('_', ' ')}. ${task.location.label}.`}
      accessibilityHint="Opens the task details"
    >
      <View style={styles.badges}>
        <StatusBadge status={task.status} />
        {isOpen && (task.priority === 'critical' || task.priority === 'high') ? (
          <Badge
            label={`${priority.label} priority`}
            color={priority.color}
            background={priority.subtleColor}
            dot={false}
          />
        ) : null}
        <AppText variant="caption" color="textMuted" style={styles.id}>
          {task.id}
        </AppText>
      </View>

      <AppText variant="bodyStrong">{task.title}</AppText>

      <View style={styles.meta}>
        <MapPin size={theme.sizes.icon.sm} color={theme.colors.textMuted} />
        <AppText variant="label" color="textSecondary" numberOfLines={1} style={styles.metaText}>
          {task.location.label}
        </AppText>
      </View>

      {isOpen ? (
        <View style={styles.meta}>
          <Clock
            size={theme.sizes.icon.sm}
            color={due.overdue ? theme.colors.error : theme.colors.textMuted}
          />
          <AppText
            variant="label"
            color={due.overdue ? 'error' : 'textSecondary'}
            style={styles.metaText}
          >
            {due.label}
          </AppText>
        </View>
      ) : null}

      {task.status === 'in_progress' ? (
        <View style={styles.progressRow}>
          <View style={styles.progressTrack}>
            <View style={[styles.progressFill, { width: `${task.progress}%` }]} />
          </View>
          <AppText variant="caption" color="textSecondary">
            {task.progress}%
          </AppText>
        </View>
      ) : null}

      {task.openObstacle || task.assistanceRequested ? (
        <View style={styles.flags}>
          {task.openObstacle ? (
            <View style={styles.meta}>
              <AlertTriangle size={theme.sizes.icon.sm} color={theme.colors.warning} />
              <AppText variant="caption" color="warning">
                Obstacle reported
              </AppText>
            </View>
          ) : null}
          {task.assistanceRequested ? (
            <View style={styles.meta}>
              <LifeBuoy size={theme.sizes.icon.sm} color={theme.colors.primary} />
              <AppText variant="caption" color="primary">
                Assistance requested
              </AppText>
            </View>
          ) : null}
        </View>
      ) : null}
    </PressableCard>
  );
}

export const TaskCard = memo(TaskCardComponent);

const styles = StyleSheet.create({
  badges: {
    flexDirection: 'row',
    alignItems: 'center',
    flexWrap: 'wrap',
    gap: theme.spacing.sm,
  },
  id: {
    marginLeft: 'auto',
  },
  meta: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: theme.spacing.xs + theme.spacing.xxs,
  },
  metaText: {
    flex: 1,
  },
  progressRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: theme.spacing.sm,
  },
  progressTrack: {
    flex: 1,
    height: 6,
    borderRadius: 3,
    backgroundColor: theme.colors.surfaceMuted,
    overflow: 'hidden',
  },
  progressFill: {
    height: '100%',
    borderRadius: 3,
    backgroundColor: theme.colors.secondary,
  },
  flags: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: theme.spacing.lg,
  },
});
