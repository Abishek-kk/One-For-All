import { Check } from 'lucide-react-native';
import { Pressable, StyleSheet, View } from 'react-native';

import { theme, type ColorToken } from '@/theme';

import { AppText } from './AppText';

export interface ChoiceChipProps {
  label: string;
  selected: boolean;
  onPress: () => void;
  disabled?: boolean;
  /** Small colour dot before the label, e.g. for severity levels. */
  dotColor?: ColorToken;
  /** Colours used while selected. Defaults to the primary colour. */
  selectedColor?: ColorToken;
  selectedBackground?: ColorToken;
}

const CHIP_HEIGHT = 44;

/** Single-choice option. Place inside a view with `accessibilityRole="radiogroup"`. */
export function ChoiceChip({
  label,
  selected,
  onPress,
  disabled = false,
  dotColor,
  selectedColor = 'primary',
  selectedBackground = 'primarySubtle',
}: ChoiceChipProps) {
  const accent = theme.colors[selectedColor];

  return (
    <Pressable
      accessibilityRole="radio"
      accessibilityLabel={label}
      accessibilityState={{ checked: selected, disabled }}
      disabled={disabled}
      onPress={onPress}
      hitSlop={theme.spacing.xxs}
      style={({ pressed }) => [
        styles.chip,
        selected
          ? { borderColor: accent, backgroundColor: theme.colors[selectedBackground] }
          : pressed && styles.pressed,
        selected && styles.selected,
        disabled && styles.disabled,
      ]}
    >
      {selected && !dotColor ? (
        <Check size={theme.sizes.icon.sm} color={accent} strokeWidth={2.5} />
      ) : null}
      {dotColor ? <View style={[styles.dot, { backgroundColor: theme.colors[dotColor] }]} /> : null}
      <AppText
        variant="label"
        numberOfLines={1}
        style={[
          { color: selected ? accent : theme.colors.textPrimary },
          selected && styles.labelSelected,
        ]}
      >
        {label}
      </AppText>
    </Pressable>
  );
}

const DOT_SIZE = 8;

const styles = StyleSheet.create({
  chip: {
    minHeight: CHIP_HEIGHT,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: theme.spacing.xs + theme.spacing.xxs,
    paddingHorizontal: theme.spacing.md,
    borderRadius: theme.radius.md,
    borderWidth: theme.sizes.borderWidth,
    borderColor: theme.colors.borderStrong,
    backgroundColor: theme.colors.surface,
  },
  selected: {
    borderWidth: 2,
  },
  pressed: {
    backgroundColor: theme.colors.surfaceMuted,
  },
  disabled: {
    opacity: 0.5,
  },
  dot: {
    width: DOT_SIZE,
    height: DOT_SIZE,
    borderRadius: DOT_SIZE / 2,
  },
  labelSelected: {
    fontWeight: theme.fontWeights.semibold,
  },
});
