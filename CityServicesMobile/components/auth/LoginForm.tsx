import { CircleAlert, IdCard, LockKeyhole, LogIn } from 'lucide-react-native';
import { useRef, useState } from 'react';
import { Alert, Pressable, StyleSheet, View, type TextInputInstance } from 'react-native';

import { AppButton, AppText, Checkbox } from '@/components/ui';
import { signIn } from '@/services/authService';
import { theme } from '@/theme';
import type { LoginField, LoginFieldErrors, Technician } from '@/types/auth';
import { hasErrors, validateLoginForm } from '@/utils/validation';

import { LoginInput } from './LoginInput';

export interface LoginFormProps {
  onSuccess: (technician: Technician) => void;
}

export function LoginForm({ onSuccess }: LoginFormProps) {
  const [employeeId, setEmployeeId] = useState('');
  const [password, setPassword] = useState('');
  const [rememberMe, setRememberMe] = useState(false);
  const [fieldErrors, setFieldErrors] = useState<LoginFieldErrors>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const passwordRef = useRef<TextInputInstance>(null);
  // State updates are async, so a ref blocks a fast double-tap before re-render.
  const inFlight = useRef(false);

  const clearError = (field: LoginField) => {
    setFormError(null);
    setFieldErrors((current) => {
      if (!current[field]) return current;
      const { [field]: _removed, ...rest } = current;
      return rest;
    });
  };

  const handleSubmit = async () => {
    if (inFlight.current) return;

    const errors = validateLoginForm(employeeId, password);
    setFieldErrors(errors);
    setFormError(null);
    if (hasErrors(errors)) return;

    inFlight.current = true;
    setSubmitting(true);
    try {
      const result = await signIn({ employeeId: employeeId.trim(), password, rememberMe });
      if (result.ok) {
        onSuccess(result.technician);
      } else {
        setFormError(result.message);
      }
    } catch {
      setFormError('Unable to sign in right now. Check your connection and try again.');
    } finally {
      inFlight.current = false;
      setSubmitting(false);
    }
  };

  const handleForgotPassword = () => {
    Alert.alert(
      'Forgot password',
      'Contact your department supervisor or the IT service desk to reset your password.',
    );
  };

  return (
    <View style={styles.form}>
      {formError ? (
        <View style={styles.formError} accessibilityRole="alert">
          <CircleAlert size={theme.sizes.icon.md} color={theme.colors.error} />
          <AppText variant="label" color="error" style={styles.formErrorText}>
            {formError}
          </AppText>
        </View>
      ) : null}

      <LoginInput
        label="Employee ID"
        icon={IdCard}
        placeholder="e.g. WM-10482"
        value={employeeId}
        onChangeText={(value) => {
          setEmployeeId(value);
          clearError('employeeId');
        }}
        error={fieldErrors.employeeId}
        editable={!submitting}
        autoCapitalize="characters"
        autoCorrect={false}
        autoComplete="username"
        textContentType="username"
        returnKeyType="next"
        submitBehavior="submit"
        onSubmitEditing={() => passwordRef.current?.focus()}
      />

      <LoginInput
        ref={passwordRef}
        label="Password"
        icon={LockKeyhole}
        placeholder="Enter your password"
        value={password}
        onChangeText={(value) => {
          setPassword(value);
          clearError('password');
        }}
        error={fieldErrors.password}
        editable={!submitting}
        secure
        autoCapitalize="none"
        autoCorrect={false}
        autoComplete="current-password"
        textContentType="password"
        returnKeyType="go"
        onSubmitEditing={handleSubmit}
      />

      <View style={styles.optionsRow}>
        <Checkbox
          label="Remember me"
          checked={rememberMe}
          onChange={setRememberMe}
          disabled={submitting}
        />
        <Pressable
          accessibilityRole="link"
          onPress={handleForgotPassword}
          disabled={submitting}
          hitSlop={theme.spacing.sm}
          style={styles.link}
        >
          {({ pressed }) => (
            <AppText variant="label" color="primary" style={pressed && styles.linkPressed}>
              Forgot password?
            </AppText>
          )}
        </Pressable>
      </View>

      <AppButton
        title={submitting ? 'Signing in' : 'Log in'}
        icon={LogIn}
        size="lg"
        fullWidth
        loading={submitting}
        onPress={handleSubmit}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  form: {
    gap: theme.spacing.lg,
  },
  formError: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: theme.spacing.sm,
    padding: theme.spacing.md,
    borderRadius: theme.radius.md,
    backgroundColor: theme.colors.errorSubtle,
  },
  formErrorText: {
    flex: 1,
  },
  optionsRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    flexWrap: 'wrap',
    marginTop: -theme.spacing.xs,
  },
  link: {
    minHeight: theme.sizes.touchTarget,
    justifyContent: 'center',
  },
  linkPressed: {
    textDecorationLine: 'underline',
  },
});
