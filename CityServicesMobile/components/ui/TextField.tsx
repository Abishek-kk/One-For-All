import { useId, useState, type Ref } from 'react';
import {
  StyleSheet,
  TextInput,
  View,
  type TextInputInstance,
  type TextInputProps,
} from 'react-native';

import { theme } from '@/theme';

import { AppText } from './AppText';
import { FormField } from './FormField';

export interface TextFieldProps extends Omit<TextInputProps, 'style'> {
  label: string;
  error?: string;
  helperText?: string;
  optional?: boolean;
  /** Show a character counter when `maxLength` is set. */
  showCount?: boolean;
  ref?: Ref<TextInputInstance>;
}

const SINGLE_LINE_HEIGHT = 52;
const MULTILINE_MIN_HEIGHT = 128;

export function TextField({
  label,
  error,
  helperText,
  optional,
  showCount = false,
  multiline = false,
  maxLength,
  value = '',
  editable = true,
  onFocus,
  onBlur,
  ref,
  ...rest
}: TextFieldProps) {
  const labelId = useId();
  const [focused, setFocused] = useState(false);
  const hasError = Boolean(error);

  return (
    <FormField
      label={label}
      labelId={labelId}
      error={error}
      helperText={helperText}
      optional={optional}
    >
      <View
        style={[
          styles.field,
          multiline ? styles.multiline : styles.singleLine,
          {
            borderColor: hasError
              ? theme.colors.error
              : focused
                ? theme.colors.primary
                : theme.colors.borderStrong,
          },
          (focused || hasError) && styles.fieldEmphasis,
          !editable && styles.fieldDisabled,
        ]}
      >
        <TextInput
          ref={ref}
          style={[styles.input, multiline && styles.inputMultiline]}
          value={value}
          multiline={multiline}
          maxLength={maxLength}
          editable={editable}
          textAlignVertical={multiline ? 'top' : 'center'}
          placeholderTextColor={theme.colors.textMuted}
          selectionColor={theme.colors.primary}
          accessibilityLabel={label}
          accessibilityLabelledBy={labelId}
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
      </View>

      {showCount && maxLength ? (
        <AppText variant="caption" color="textMuted" align="right" style={styles.counter}>
          {value.length}/{maxLength}
        </AppText>
      ) : null}
    </FormField>
  );
}

const styles = StyleSheet.create({
  field: {
    paddingHorizontal: theme.spacing.lg,
    borderRadius: theme.radius.md,
    borderWidth: theme.sizes.borderWidth,
    backgroundColor: theme.colors.surface,
  },
  singleLine: {
    minHeight: SINGLE_LINE_HEIGHT,
    justifyContent: 'center',
  },
  multiline: {
    minHeight: MULTILINE_MIN_HEIGHT,
    paddingVertical: theme.spacing.md,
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
    paddingVertical: 0,
    color: theme.colors.textPrimary,
    fontSize: theme.typography.body.fontSize,
  },
  inputMultiline: {
    flex: 1,
    minHeight: MULTILINE_MIN_HEIGHT - theme.spacing.md * 2,
    lineHeight: theme.typography.body.lineHeight,
  },
  counter: {
    marginTop: -theme.spacing.xs,
  },
});
