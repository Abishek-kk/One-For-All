import type { LucideIcon } from 'lucide-react-native';
import { Pressable, StyleSheet, View } from 'react-native';

import { theme } from '@/theme';

import { AppText } from './AppText';

export interface SelectableTileProps {
  title: string;
  description?: string;
  icon: LucideIcon;
  selected: boolean;
  onPress: () => void;
  disabled?: boolean;
}

const ICON_TILE = 40;
const RADIO_SIZE = 20;

/** Large single-choice option with an icon. Place inside a `radiogroup`. */
export function SelectableTile({
  title,
  description,
  icon: Icon,
  selected,
  onPress,
  disabled = false,
}: SelectableTileProps) {
  return (
    <Pressable
      accessibilityRole="radio"
      accessibilityLabel={description ? `${title}. ${description}` : title}
      accessibilityState={{ checked: selected, disabled }}
      disabled={disabled}
      onPress={onPress}
      style={({ pressed }) => [
        styles.tile,
        selected ? styles.tileSelected : pressed && styles.tilePressed,
        disabled && styles.disabled,
      ]}
    >
      <View style={styles.top}>
        <View style={[styles.iconTile, selected && styles.iconTileSelected]}>
          <Icon
            size={theme.sizes.icon.md}
            color={selected ? theme.colors.onPrimary : theme.colors.primary}
            strokeWidth={2}
          />
        </View>
        <View style={[styles.radio, selected && styles.radioSelected]}>
          {selected ? <View style={styles.radioDot} /> : null}
        </View>
      </View>

      <View style={styles.text}>
        <AppText variant="bodyStrong" color={selected ? 'primary' : 'textPrimary'}>
          {title}
        </AppText>
        {description ? (
          <AppText variant="caption" color="textSecondary">
            {description}
          </AppText>
        ) : null}
      </View>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  tile: {
    flexBasis: '47%',
    flexGrow: 1,
    gap: theme.spacing.md,
    padding: theme.spacing.md,
    borderRadius: theme.radius.md,
    borderWidth: theme.sizes.borderWidth,
    borderColor: theme.colors.borderStrong,
    backgroundColor: theme.colors.surface,
  },
  // Border grows to 2px; padding shrinks by 1px so content does not shift.
  tileSelected: {
    borderWidth: 2,
    padding: theme.spacing.md - 1,
    borderColor: theme.colors.primary,
    backgroundColor: theme.colors.primarySubtle,
  },
  tilePressed: {
    backgroundColor: theme.colors.surfaceMuted,
  },
  disabled: {
    opacity: 0.5,
  },
  top: {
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
  iconTileSelected: {
    backgroundColor: theme.colors.primary,
  },
  radio: {
    width: RADIO_SIZE,
    height: RADIO_SIZE,
    borderRadius: RADIO_SIZE / 2,
    borderWidth: 2,
    borderColor: theme.colors.borderStrong,
    alignItems: 'center',
    justifyContent: 'center',
  },
  radioSelected: {
    borderColor: theme.colors.primary,
  },
  radioDot: {
    width: RADIO_SIZE / 2,
    height: RADIO_SIZE / 2,
    borderRadius: RADIO_SIZE / 4,
    backgroundColor: theme.colors.primary,
  },
  text: {
    gap: theme.spacing.xxs,
  },
});
