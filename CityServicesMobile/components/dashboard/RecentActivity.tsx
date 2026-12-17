import { Fragment } from 'react';
import { StyleSheet, View } from 'react-native';

import { StatusBadge } from '@/components/common';
import { AppCard, AppText, Divider } from '@/components/ui';
import { theme } from '@/theme';
import type { ActivityItem } from '@/types/dashboard';
import { formatRelativeTime } from '@/utils/date';

import { SectionHeader } from './SectionHeader';

export interface RecentActivityProps {
  items: ActivityItem[];
  onViewAll: () => void;
}

export function RecentActivity({ items, onViewAll }: RecentActivityProps) {
  return (
    <View style={styles.section}>
      <SectionHeader title="Recent Activity" actionLabel="View All" onActionPress={onViewAll} />

      <AppCard padding="none">
        {items.length === 0 ? (
          <AppText variant="body" color="textMuted" align="center" style={styles.empty}>
            No recent activity yet.
          </AppText>
        ) : (
          items.map((item, index) => (
            <Fragment key={item.id}>
              {index > 0 ? <Divider style={styles.divider} /> : null}
              <ActivityRow item={item} />
            </Fragment>
          ))
        )}
      </AppCard>
    </View>
  );
}

function ActivityRow({ item }: { item: ActivityItem }) {
  return (
    <View style={styles.row} accessible>
      <View style={styles.rowTop}>
        <AppText variant="bodyStrong" numberOfLines={1} style={styles.title}>
          {item.title}
        </AppText>
        <AppText variant="caption" color="textMuted">
          {formatRelativeTime(item.timestamp)}
        </AppText>
      </View>
      <AppText variant="label" color="textSecondary" numberOfLines={2}>
        {item.description}
      </AppText>
      <StatusBadge status={item.status} />
    </View>
  );
}

const styles = StyleSheet.create({
  section: {
    gap: theme.spacing.sm,
  },
  row: {
    gap: theme.spacing.xs + theme.spacing.xxs,
    padding: theme.spacing.lg,
  },
  rowTop: {
    flexDirection: 'row',
    alignItems: 'baseline',
    gap: theme.spacing.md,
  },
  title: {
    flex: 1,
  },
  divider: {
    marginHorizontal: theme.spacing.lg,
  },
  empty: {
    padding: theme.spacing.xl,
  },
});
