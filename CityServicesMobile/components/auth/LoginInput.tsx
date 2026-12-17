import type { LucideIcon } from 'lucide-react-native';
import { CircleAlert, Eye, EyeOff } from 'lucide-react-native';
import { useState, type Ref } from 'react';
import {
  Pressable,
  StyleSheet,
  TextInput,
  View,
  type TextInputInstance,
  type TextInputProps,
} from 'react-native';

import { AppText } from '@/components/ui';
import { theme } from '@/theme';

export interface LoginInputProps extends Omit<TextInputProps, 'style' | 'secureTextEntry'> {
  label: string;
  icon: LucideIcon;
  error?: string;
  /** Masks the value and shows a show/hide toggle. */
  secure?: boolean;
  ref?: Ref<TextInputInstance>;
}

const INPUT_HEIGHT = 52;

export function LoginInput({
  label,
  icon: Icon,
  error,
  secure = false,
  editable = true,
  onFocus,
  onBlur,
  ref,
  ...rest
}: LoginInputProps) {
  const [focused, setFocused] = useState(false);
  const [hidden, setHidden] = useState(true);

  const hasError = Boolean(error);
  const borderColor = hasError
    ? theme.colors.error
    : focused
      ? theme.colors.primary
      : theme.colors.borderStrong;
  const iconColor = hasError
    ? theme.colors.error
    : focused
      ? theme.colors.primary
      : theme.colors.textMuted;

  return (
    <View style={styles.container}>
      <AppText variant="label" color="textSecondary" nativeID={`${label}-label`}>
        {label}
      </AppText>

      <View
        style={[
          styles.field,
          { borderColor },
          (focused || hasError) && styles.fieldEmphasis,
          !editable && styles.fieldDisabled,
        ]}
      >
        <Icon size={theme.sizes.icon.md} color={iconColor} strokeWidth={2} />

        <TextInput
          ref={ref}
          style={styles.input}
          editable={editable}
          secureTextEntry={secure && hidden}
          placeholderTextColor={theme.colors.textMuted}
          selectionColor={theme.colors.primary}
          accessibilityLabel={label}
          accessibilityLabelledBy={`${label}-label`}
          accessibilityHint={error}
          onFocus={(event) => {
            setFocused(true);
            onFocus?.(event);
          }}
          onBlur={(event) => {
            setFocused(false);
            onBlur?.(event);
          }}
          {...rest}
        />

        {secure ? (
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={hidden ? 'Show password' : 'Hide password'}
            onPress={() => setHidden((value) => !value)}
            hitSlop={theme.spacing.sm}
            style={styles.toggle}
          >
            {hidden ? (
              <Eye size={theme.sizes.icon.md} color={theme.colors.textMuted} />
            ) : (
              <EyeOff size={theme.sizes.icon.md} color={theme.colors.textMuted} />
            )}
          </Pressable>
        ) : null}
      </View>

      {hasError ? (
        <View style={styles.errorRow} accessibilityLiveRegion="polite">
          <CircleAlert size={theme.sizes.icon.sm} color={theme.colors.error} />
          <AppText variant="caption" color="error">
            {error}
          </AppText>
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    gap: theme.spacing.xs + theme.spacing.xxs,
  },
  field: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: theme.spacing.md,
    minHeight: INPUT_HEIGHT,
    paddingHorizontal: theme.spacing.lg,
    borderRadius: theme.radius.md,
    borderWidth: theme.sizes.borderWidth,
    backgroundColor: theme.colors.surface,
  },
  // Thicker border on focus/error; padding shrinks to compensate so text does not shift.
  fieldEmphasis: {
    borderWidth: 2,
    paddingHorizontal: theme.spacing.lg - 1,
  },
  fieldDisabled: {
    backgroundColor: theme.colors.surfaceMuted,
  },
  input: {
    flex: 1,
    alignSelf: 'stretch',
    paddingVertical: 0,
    color: theme.colors.textPrimary,
    fontSize: theme.typography.body.fontSize,
  },
  toggle: {
    height: theme.sizes.touchTarget,
    justifyContent: 'center',
    marginRight: -theme.spacing.xs,
  },
  errorRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: theme.spacing.xs,
  },
});
