import { StyleSheet, View } from 'react-native';

import { PhotoThumbnails } from '@/components/common/PhotoThumbnails';
import { AppText } from '@/components/ui';
import { theme, type ColorToken } from '@/theme';
import type { TaskUpdate, TaskUpdateType } from '@/types/tasks';
import { formatDateTime } from '@/utils/date';

const updateLabels: Record<TaskUpdateType, { label: string; color: ColorToken }> = {
  started: { label: 'Work started', color: 'secondary' },
  progress: { label: 'Progress update', color: 'primary' },
  obstacle: { label: 'Obstacle reported', color: 'warning' },
  assistance: { label: 'Assistance requested', color: 'primary' },
  completed: { label: 'Work completed', color: 'success' },
};

export interface TaskUpdateTimelineProps {
  updates: TaskUpdate[];
}

/** Newest-first list of progress updates recorded on a task. */
export function TaskUpdateTimeline({ updates }: TaskUpdateTimelineProps) {
  if (updates.length === 0) {
    return (
      <AppText variant="label" color="textMuted">
        No updates yet. Updates appear here once work starts.
      </AppText>
    );
  }
  const ordered = [...updates].reverse();
  return (
    <View>
      {ordered.map((update, index) => {
        const meta = updateLabels[update.type];
        const last = index === ordered.length - 1;
        return (
          <View key={update.id} style={styles.item}>
            <View style={styles.rail}>
              <View style={[styles.dot, { backgroundColor: theme.colors[meta.color] }]} />
              {!last ? <View style={styles.line} /> : null}
            </View>
            <View style={styles.body}>
              <AppText variant="label" style={styles.title}>
                {meta.label}
                {update.progress !== null && update.type === 'progress'
                  ? ` · ${update.progress}%`
                  : ''}
              </AppText>
              {update.detail ? (
                <AppText variant="label" color="textSecondary">
                  {update.detail}
                </AppText>
              ) : null}
              <AppText variant="label" color="textSecondary">
                {update.note}
              </AppText>
              <PhotoThumbnails uris={update.photoUris} label="Update photo" />
              <AppText variant="caption" color="textMuted">
                {formatDateTime(update.createdAt)}
              </AppText>
            </View>
          </View>
        );
      })}
    </View>
  );
}

const DOT = 10;

const styles = StyleSheet.create({
  item: {
    flexDirection: 'row',
    gap: theme.spacing.md,
  },
  rail: {
    alignItems: 'center',
    width: DOT,
    paddingTop: 5,
  },
  dot: {
    width: DOT,
    height: DOT,
    borderRadius: DOT / 2,
  },
  line: {
    flex: 1,
    width: 2,
    marginTop: theme.spacing.xs,
    backgroundColor: theme.colors.border,
  },
  body: {
    flex: 1,
    gap: theme.spacing.xxs,
    paddingBottom: theme.spacing.lg,
  },
  title: {
    fontWeight: theme.fontWeights.semibold,
  },
});
