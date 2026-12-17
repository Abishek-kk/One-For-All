import {
  AlertTriangle,
  CheckCheck,
  CircleCheckBig,
  FileText,
  Gavel,
  LifeBuoy,
  Play,
  ScanSearch,
  TrendingUp,
  type LucideIcon,
} from 'lucide-react-native';
import { memo } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';

import { AppText } from '@/components/ui';
import { theme, type ColorToken } from '@/theme';
import type { HistoryCategory, HistoryEvent, HistoryKind } from '@/types/history';
import { formatDateTime } from '@/utils/date';

export const historyKindAppearance: Record<
  HistoryKind,
  { icon: LucideIcon; color: ColorToken; category: HistoryCategory }
> = {
  report_submitted: { icon: FileText, color: 'primary', category: 'reports' },
  task_started: { icon: Play, color: 'secondary', category: 'tasks' },
  progress_updated: { icon: TrendingUp, color: 'secondary', category: 'tasks' },
  obstacle_reported: { icon: AlertTriangle, color: 'warning', category: 'tasks' },
  assistance_requested: { icon: LifeBuoy, color: 'primary', category: 'tasks' },
  task_completed: { icon: CircleCheckBig, color: 'success', category: 'tasks' },
  verification_submitted: { icon: ScanSearch, color: 'secondary', category: 'verifications' },
  plan_decision: { icon: Gavel, color: 'textSecondary', category: 'plans' },
  plan_acknowledged: { icon: CheckCheck, color: 'primary', category: 'plans' },
};

export interface HistoryRowProps {
  event: HistoryEvent;
  onPress?: (event: HistoryEvent) => void;
}

function HistoryRowComponent({ event, onPress }: HistoryRowProps) {
  const appearance = historyKindAppearance[event.kind];
  const Icon = appearance.icon;
  const content = (
    <>
      <View style={styles.icon}>
        <Icon size={theme.sizes.icon.md} color={theme.colors[appearance.color]} />
      </View>
      <View style={styles.body}>
        <AppText variant="bodyStrong" numberOfLines={2}>
          {event.title}
        </AppText>
        <AppText variant="label" color="textSecondary" numberOfLines={2}>
          {event.description}
        </AppText>
        <AppText variant="caption" color="textMuted">
          {formatDateTime(event.at)}
        </AppText>
      </View>
    </>
  );

  if (!onPress || !event.link || event.link.kind === 'history') {
    return (
      <View style={styles.row} accessible>
        {content}
      </View>
    );
  }
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityHint="Opens the related item"
      onPress={() => onPress(event)}
      style={({ pressed }) => [styles.row, pressed && styles.pressed]}
    >
      {content}
    </Pressable>
  );
}

export const HistoryRow = memo(HistoryRowComponent);

const ICON = 36;

const styles = StyleSheet.create({
  row: {
    flexDirection: 'row',
    gap: theme.spacing.md,
    paddingVertical: theme.spacing.md,
    paddingHorizontal: theme.spacing.lg,
  },
  pressed: {
    backgroundColor: theme.colors.surfaceMuted,
  },
  icon: {
    width: ICON,
    height: ICON,
    borderRadius: ICON / 2,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: theme.colors.surfaceMuted,
  },
  body: {
    flex: 1,
    gap: theme.spacing.xxs,
  },
});
