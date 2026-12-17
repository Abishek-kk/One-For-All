import type { LucideIcon } from 'lucide-react-native';
import {
  ActivityIndicator,
  Pressable,
  StyleSheet,
  View,
  type PressableProps,
  type StyleProp,
  type ViewStyle,
} from 'react-native';

import { theme, type ColorToken } from '@/theme';

import { AppText } from './AppText';

export type ButtonVariant = 'primary' | 'secondary' | 'outline' | 'ghost';
export type ButtonSize = 'sm' | 'md' | 'lg';

export interface AppButtonProps extends Omit<PressableProps, 'style' | 'children'> {
  title: string;
  variant?: ButtonVariant;
  size?: ButtonSize;
  icon?: LucideIcon;
  iconPosition?: 'left' | 'right';
  loading?: boolean;
  fullWidth?: boolean;
  style?: StyleProp<ViewStyle>;
}

interface VariantStyle {
  background: ColorToken | 'transparent';
  pressedBackground: ColorToken;
  foreground: ColorToken;
  border?: ColorToken;
}

const variantStyles: Record<ButtonVariant, VariantStyle> = {
  primary: { background: 'primary', pressedBackground: 'primaryPressed', foreground: 'onPrimary' },
  secondary: {
    background: 'primarySubtle',
    pressedBackground: 'borderStrong',
    foreground: 'primary',
  },
  outline: {
    background: 'surface',
    pressedBackground: 'surfaceMuted',
    foreground: 'textPrimary',
    border: 'borderStrong',
  },
  ghost: { background: 'transparent', pressedBackground: 'surfaceMuted', foreground: 'primary' },
};

const resolveColor = (token: ColorToken | 'transparent') =>
  token === 'transparent' ? 'transparent' : theme.colors[token];

export function AppButton({
  title,
  variant = 'primary',
  size = 'md',
  icon: Icon,
  iconPosition = 'left',
  loading = false,
  fullWidth = false,
  disabled,
  style,
  ...rest
}: AppButtonProps) {
  const isDisabled = disabled === true || loading;
  const config = variantStyles[variant];
  // Filled variants turn grey when disabled; ghost and outline keep their background.
  const disabledBackground =
    variant === 'ghost' || variant === 'outline'
      ? resolveColor(config.background)
      : theme.colors.disabled;
  const foreground = isDisabled ? theme.colors.onDisabled : theme.colors[config.foreground];
  const iconSize = size === 'sm' ? theme.sizes.icon.sm : theme.sizes.icon.md;

  const iconElement = Icon ? <Icon size={iconSize} color={foreground} strokeWidth={2} /> : null;

  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={title}
      accessibilityState={{ disabled: isDisabled, busy: loading }}
      disabled={isDisabled}
      style={({ pressed }) => [
        styles.base,
        {
          minHeight: theme.sizes.buttonHeight[size],
          paddingHorizontal: size === 'sm' ? theme.spacing.md : theme.spacing.xl,
          backgroundColor: isDisabled
            ? disabledBackground
            : pressed
              ? theme.colors[config.pressedBackground]
              : resolveColor(config.background),
          borderColor: config.border ? theme.colors[config.border] : 'transparent',
        },
        fullWidth && styles.fullWidth,
        style,
      ]}
      {...rest}
    >
      {loading ? (
        <ActivityIndicator color={foreground} />
      ) : (
        <View style={styles.content}>
          {iconPosition === 'left' && iconElement}
          <AppText
            variant={size === 'sm' ? 'label' : 'bodyStrong'}
            style={{ color: foreground }}
            numberOfLines={1}
          >
            {title}
          </AppText>
          {iconPosition === 'right' && iconElement}
        </View>
      )}
    </Pressable>
  );
}

const styles = StyleSheet.create({
  base: {
    alignItems: 'center',
    justifyContent: 'center',
    borderRadius: theme.radius.md,
    borderWidth: theme.sizes.borderWidth,
  },
  fullWidth: {
    alignSelf: 'stretch',
  },
  content: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: theme.spacing.sm,
  },
});
