import type { ReactNode } from 'react';
import { StyleSheet, View } from 'react-native';

import { theme } from '@/theme';

import { AppText } from './AppText';

export interface InfoRowProps {
  label: string;
  value?: string;
  /** Custom value content, used instead of `value`. */
  children?: ReactNode;
  /** Stack label above value; better for long values. */
  stacked?: boolean;
}

export function InfoRow({ label, value, children, stacked = false }: InfoRowProps) {
  return (
    <View style={[styles.row, stacked && styles.stacked]}>
      <AppText variant="label" color="textMuted" style={!stacked && styles.label}>
        {label}
      </AppText>
      {children ?? (
        <AppText variant={stacked ? 'body' : 'label'} style={!stacked && styles.value} selectable>
          {value}
        </AppText>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  row: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    justifyContent: 'space-between',
    gap: theme.spacing.lg,
    paddingVertical: theme.spacing.sm,
  },
  stacked: {
    flexDirection: 'column',
    gap: theme.spacing.xxs,
  },
  label: {
    flexShrink: 0,
    maxWidth: '45%',
  },
  value: {
    flex: 1,
    textAlign: 'right',
  },
});
