import type { ReactNode } from 'react';
import { StyleSheet, View } from 'react-native';

import { AppCard } from '@/components/ui';
import { theme } from '@/theme';

import { SectionHeader } from './SectionHeader';

export interface SectionProps {
  title: string;
  actionLabel?: string;
  onActionPress?: () => void;
  children: ReactNode;
  /** Render children directly instead of inside a card. */
  bare?: boolean;
}

/** Titled content block used on detail screens. */
export function Section({
  title,
  actionLabel,
  onActionPress,
  children,
  bare = false,
}: SectionProps) {
  return (
    <View style={styles.section}>
      <SectionHeader title={title} actionLabel={actionLabel} onActionPress={onActionPress} />
      {bare ? children : <AppCard style={styles.card}>{children}</AppCard>}
    </View>
  );
}

const styles = StyleSheet.create({
  section: {
    gap: theme.spacing.sm,
  },
  card: {
    gap: theme.spacing.xs,
  },
});
