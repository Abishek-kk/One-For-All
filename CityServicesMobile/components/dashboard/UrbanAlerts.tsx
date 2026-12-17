import {
  ChevronRight,
  Info,
  OctagonAlert,
  TriangleAlert,
  type LucideIcon,
} from 'lucide-react-native';
import { Pressable, StyleSheet, View } from 'react-native';

import { SectionHeader } from '@/components/common';
import { AppText } from '@/components/ui';
import { alertLevelAppearance } from '@/constants/statusAppearance';
import { theme } from '@/theme';
import type { AlertLevel, UrbanAlert } from '@/types/dashboard';
import { formatRelativeTime } from '@/utils/date';

export interface UrbanAlertsProps {
  title: string;
  alerts: UrbanAlert[];
  onOpen: (alert: UrbanAlert) => void;
}

const levelIcons: Record<AlertLevel, LucideIcon> = {
  critical: OctagonAlert,
  warning: TriangleAlert,
  info: Info,
};

export function UrbanAlerts({ title, alerts, onOpen }: UrbanAlertsProps) {
  if (alerts.length === 0) return null;
  return (
    <View style={styles.section}>
      <SectionHeader title={title} />
      <View style={styles.list}>
        {alerts.map((alert) => {
          const appearance = alertLevelAppearance[alert.level];
          const Icon = levelIcons[alert.level];
          const content = (
            <>
              <Icon size={theme.sizes.icon.md} color={theme.colors[appearance.color]} />
              <View style={styles.body}>
                <AppText variant="bodyStrong">{alert.title}</AppText>
                <AppText variant="label" color="textSecondary">
                  {alert.body}
                </AppText>
                <AppText variant="caption" color="textMuted">
                  {formatRelativeTime(alert.issuedAt)}
                </AppText>
              </View>
              {alert.link ? (
                <ChevronRight size={theme.sizes.icon.md} color={theme.colors.textMuted} />
              ) : null}
            </>
          );
          const style = [styles.alert, { backgroundColor: theme.colors[appearance.subtleColor] }];
          return alert.link ? (
            <Pressable
              key={alert.id}
              accessibilityRole="button"
              accessibilityLabel={`${appearance.label} alert. ${alert.title}. ${alert.body}`}
              onPress={() => onOpen(alert)}
              style={({ pressed }) => [style, pressed && styles.pressed]}
            >
              {content}
            </Pressable>
          ) : (
            <View
              key={alert.id}
              style={style}
              accessible
              accessibilityLabel={`${appearance.label} alert. ${alert.title}. ${alert.body}`}
            >
              {content}
            </View>
          );
        })}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  section: {
    gap: theme.spacing.sm,
  },
  list: {
    gap: theme.spacing.sm,
  },
  alert: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: theme.spacing.md,
    padding: theme.spacing.lg,
    borderRadius: theme.radius.md,
  },
  pressed: {
    opacity: 0.8,
  },
  body: {
    flex: 1,
    gap: theme.spacing.xxs,
  },
});
