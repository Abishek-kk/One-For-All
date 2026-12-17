import { CircleAlert } from 'lucide-react-native';
import type { ReactNode } from 'react';
import { StyleSheet, View, type StyleProp, type ViewStyle } from 'react-native';

import { theme } from '@/theme';

import { AppText } from './AppText';

export interface FormFieldProps {
  label: string;
  children: ReactNode;
  error?: string;
  /** Neutral guidance shown under the control when there is no error. */
  helperText?: string;
  optional?: boolean;
  /** Used to link the label to a control via `accessibilityLabelledBy`. */
  labelId?: string;
  style?: StyleProp<ViewStyle>;
}

/** Label, control and validation message laid out consistently for any form control. */
export function FormField({
  label,
  children,
  error,
  helperText,
  optional = false,
  labelId,
  style,
}: FormFieldProps) {
  return (
    <View style={[styles.container, style]}>
      <View style={styles.labelRow}>
        <AppText variant="label" color="textSecondary" nativeID={labelId}>
          {label}
        </AppText>
        {optional ? (
          <AppText variant="caption" color="textMuted">
            Optional
          </AppText>
        ) : null}
      </View>

      {children}

      {error ? (
        <View style={styles.messageRow} accessibilityLiveRegion="polite">
          <CircleAlert size={theme.sizes.icon.sm} color={theme.colors.error} />
          <AppText variant="caption" color="error" style={styles.messageText}>
            {error}
          </AppText>
        </View>
      ) : helperText ? (
        <AppText variant="caption" color="textMuted">
          {helperText}
        </AppText>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    gap: theme.spacing.sm,
  },
  labelRow: {
    flexDirection: 'row',
    alignItems: 'baseline',
    justifyContent: 'space-between',
    gap: theme.spacing.sm,
  },
  messageRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: theme.spacing.xs,
  },
  messageText: {
    flex: 1,
  },
});
