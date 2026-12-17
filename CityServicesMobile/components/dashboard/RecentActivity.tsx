import { Fragment } from 'react';
import { StyleSheet, View } from 'react-native';

import { SectionHeader } from '@/components/common';
import { HistoryRow } from '@/components/history/HistoryRow';
import { AppCard, AppText, Divider } from '@/components/ui';
import { theme } from '@/theme';
import type { HistoryEvent } from '@/types/history';

export interface RecentActivityProps {
  title: string;
  viewAllLabel: string;
  items: HistoryEvent[];
  onViewAll: () => void;
  onOpen: (event: HistoryEvent) => void;
}

export function RecentActivity({
  title,
  viewAllLabel,
  items,
  onViewAll,
  onOpen,
}: RecentActivityProps) {
  return (
    <View style={styles.section}>
      <SectionHeader title={title} actionLabel={viewAllLabel} onActionPress={onViewAll} />
      <AppCard padding="none">
        {items.length === 0 ? (
          <AppText variant="body" color="textMuted" align="center" style={styles.empty}>
            No recent activity yet.
          </AppText>
        ) : (
          items.map((item, index) => (
            <Fragment key={item.id}>
              {index > 0 ? <Divider style={styles.divider} /> : null}
              <HistoryRow event={item} onPress={onOpen} />
            </Fragment>
          ))
        )}
      </AppCard>
    </View>
  );
}

const styles = StyleSheet.create({
  section: {
    gap: theme.spacing.sm,
  },
  divider: {
    marginHorizontal: theme.spacing.lg,
  },
  empty: {
    padding: theme.spacing.xl,
  },
});
