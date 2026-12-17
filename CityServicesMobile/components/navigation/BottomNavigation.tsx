import type { LucideIcon } from 'lucide-react-native';
import { Pressable, StyleSheet, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { AppText } from '@/components/ui';
import { theme } from '@/theme';

export interface BottomNavigationItem<Key extends string = string> {
  key: Key;
  label: string;
  icon: LucideIcon;
  /** Shows a small indicator dot on the icon. */
  showBadge?: boolean;
}

export interface BottomNavigationProps<Key extends string = string> {
  items: BottomNavigationItem<Key>[];
  activeKey: Key;
  onSelect: (key: Key) => void;
}

const BAR_HEIGHT = 64;
const BADGE_SIZE = 8;

/**
 * Presentational bottom bar. It knows nothing about the router, so it can be
 * reused with any navigator (see app/(tabs)/_layout.tsx for the wiring).
 */
export function BottomNavigation<Key extends string>({
  items,
  activeKey,
  onSelect,
}: BottomNavigationProps<Key>) {
  const insets = useSafeAreaInsets();

  return (
    <View
      accessibilityRole="tablist"
      style={[styles.bar, { paddingBottom: Math.max(insets.bottom, theme.spacing.xs) }]}
    >
      {items.map(({ key, label, icon: Icon, showBadge }) => {
        const active = key === activeKey;
        const color = active ? theme.colors.primary : theme.colors.textMuted;

        return (
          <Pressable
            key={key}
            accessibilityRole="tab"
            accessibilityLabel={showBadge ? `${label}, unread items` : label}
            accessibilityState={{ selected: active }}
            onPress={() => onSelect(key)}
            style={styles.item}
          >
            <View style={[styles.indicator, active && styles.indicatorActive]} />
            <View>
              <Icon size={theme.sizes.icon.lg} color={color} strokeWidth={active ? 2.25 : 1.75} />
              {showBadge ? <View style={styles.badge} /> : null}
            </View>
            <AppText
              variant="caption"
              numberOfLines={1}
              adjustsFontSizeToFit
              minimumFontScale={0.8}
              style={[styles.label, { color }, active && styles.labelActive]}
            >
              {label}
            </AppText>
          </Pressable>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  bar: {
    flexDirection: 'row',
    backgroundColor: theme.colors.surface,
    borderTopWidth: StyleSheet.hairlineWidth,
    borderTopColor: theme.colors.borderStrong,
  },
  item: {
    flex: 1,
    minHeight: BAR_HEIGHT,
    alignItems: 'center',
    justifyContent: 'center',
    gap: theme.spacing.xxs,
    paddingHorizontal: theme.spacing.xxs,
  },
  indicator: {
    position: 'absolute',
    top: 0,
    width: 32,
    height: 3,
    borderBottomLeftRadius: 3,
    borderBottomRightRadius: 3,
  },
  indicatorActive: {
    backgroundColor: theme.colors.primary,
  },
  label: {
    marginTop: theme.spacing.xxs,
  },
  labelActive: {
    fontWeight: theme.fontWeights.semibold,
  },
  badge: {
    position: 'absolute',
    top: -1,
    right: -2,
    width: BADGE_SIZE,
    height: BADGE_SIZE,
    borderRadius: BADGE_SIZE / 2,
    backgroundColor: theme.colors.error,
    borderWidth: 1.5,
    borderColor: theme.colors.surface,
  },
});
