import { ChevronRight, type LucideIcon } from 'lucide-react-native';
import { Pressable, StyleSheet, View } from 'react-native';

import { SectionHeader } from '@/components/common';
import { AppText } from '@/components/ui';
import { theme } from '@/theme';

export interface QuickAction {
  key: string;
  label: string;
  icon: LucideIcon;
  onPress: () => void;
  /** Marks the action as not yet available in this release. */
  comingSoon?: boolean;
  /** Visually emphasise the most important action. */
  primary?: boolean;
}

export interface QuickActionsProps {
  title: string;
  actions: QuickAction[];
}

const ICON_TILE = 40;

export function QuickActions({ title, actions }: QuickActionsProps) {
  return (
    <View style={styles.section}>
      <SectionHeader title={title} />
      <View style={styles.grid}>
        {actions.map((action) => (
          <QuickActionTile key={action.key} action={action} />
        ))}
      </View>
    </View>
  );
}

function QuickActionTile({ action }: { action: QuickAction }) {
  const { label, icon: Icon, onPress, comingSoon = false, primary = false } = action;
  const foreground = primary ? theme.colors.onPrimary : theme.colors.primary;

  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={comingSoon ? `${label}, coming soon` : label}
      onPress={onPress}
      style={({ pressed }) => [
        styles.tile,
        primary ? styles.tilePrimary : styles.tileDefault,
        pressed && (primary ? styles.tilePrimaryPressed : styles.tilePressed),
      ]}
    >
      <View style={styles.tileTop}>
        <View style={[styles.iconTile, primary && styles.iconTilePrimary]}>
          <Icon size={theme.sizes.icon.md} color={foreground} strokeWidth={2} />
        </View>
        <ChevronRight
          size={theme.sizes.icon.sm}
          color={primary ? theme.colors.onPrimary : theme.colors.textMuted}
        />
      </View>
      <View>
        <AppText
          variant="bodyStrong"
          color={primary ? 'textInverse' : 'textPrimary'}
          numberOfLines={2}
        >
          {label}
        </AppText>
        {comingSoon ? (
          <AppText variant="caption" color="textMuted">
            Coming soon
          </AppText>
        ) : null}
      </View>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  section: {
    gap: theme.spacing.sm,
  },
  grid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: theme.spacing.md,
  },
  tile: {
    flexBasis: '47%',
    flexGrow: 1,
    minHeight: 104,
    justifyContent: 'space-between',
    gap: theme.spacing.md,
    padding: theme.spacing.lg,
    borderRadius: theme.radius.md,
  },
  tileDefault: {
    backgroundColor: theme.colors.surface,
    borderWidth: theme.sizes.borderWidth,
    borderColor: theme.colors.border,
  },
  tilePressed: {
    backgroundColor: theme.colors.surfaceMuted,
  },
  tilePrimary: {
    backgroundColor: theme.colors.primary,
  },
  tilePrimaryPressed: {
    backgroundColor: theme.colors.primaryPressed,
  },
  tileTop: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    justifyContent: 'space-between',
  },
  iconTile: {
    width: ICON_TILE,
    height: ICON_TILE,
    borderRadius: theme.radius.md,
    backgroundColor: theme.colors.primarySubtle,
    alignItems: 'center',
    justifyContent: 'center',
  },
  iconTilePrimary: {
    backgroundColor: 'rgba(255, 255, 255, 0.16)',
  },
});
