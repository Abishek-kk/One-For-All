import { zodResolver } from '@hookform/resolvers/zod';
import { CircleAlert, IdCard, LockKeyhole, LogIn, Mail } from 'lucide-react-native';
import { useEffect, useRef, useState } from 'react';
import { Controller, useForm } from 'react-hook-form';
import { Alert, Pressable, StyleSheet, View, type TextInputInstance } from 'react-native';

import { AppButton, AppText, Checkbox } from '@/components/ui';
import { isServerConfigured } from '@/services/server/config';
import { useAuthStore } from '@/store/authStore';
import { theme } from '@/theme';
import { loginSchema, type LoginFormValues } from '@/utils/schemas';

import { LoginInput } from './LoginInput';

export interface LoginFormProps {
  /** Lets the demo account list fill the Employee ID field. `key` changes on every pick. */
  employeeIdPreset?: { employeeId: string; key: number };
}

export function LoginForm({ employeeIdPreset }: LoginFormProps) {
  const signIn = useAuthStore((state) => state.signIn);
  const [formError, setFormError] = useState<string | null>(null);
  const passwordRef = useRef<TextInputInstance>(null);

  const {
    control,
    handleSubmit,
    setValue,
    formState: { isSubmitting },
  } = useForm<LoginFormValues>({
    resolver: zodResolver(loginSchema),
    defaultValues: { employeeId: '', password: '', rememberMe: false },
  });

  useEffect(() => {
    if (!employeeIdPreset) return;
    setValue('employeeId', employeeIdPreset.employeeId, { shouldValidate: true });
    passwordRef.current?.focus();
  }, [employeeIdPreset, setValue]);

  const onSubmit = handleSubmit(async (values) => {
    setFormError(null);
    try {
      const result = await signIn(values);
      // On success the protected routes switch over and the dashboard opens.
      if (!result.ok) setFormError(result.message);
    } catch {
      setFormError('Unable to sign in right now. Check your connection and try again.');
    }
  });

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

      <Controller
        control={control}
        name="employeeId"
        render={({ field, fieldState }) => (
          <LoginInput
            {...(isServerConfigured ? workEmailInput : employeeIdInput)}
            value={field.value}
            onChangeText={(value) => {
              field.onChange(value);
              setFormError(null);
            }}
            onBlur={field.onBlur}
            error={fieldState.error?.message}
            editable={!isSubmitting}
            autoCorrect={false}
            returnKeyType="next"
            submitBehavior="submit"
            onSubmitEditing={() => passwordRef.current?.focus()}
          />
        )}
      />

      <Controller
        control={control}
        name="password"
        render={({ field, fieldState }) => (
          <LoginInput
            ref={passwordRef}
            label="Password"
            icon={LockKeyhole}
            placeholder="Enter your password"
            value={field.value}
            onChangeText={(value) => {
              field.onChange(value);
              setFormError(null);
            }}
            onBlur={field.onBlur}
            error={fieldState.error?.message}
            editable={!isSubmitting}
            secure
            autoCapitalize="none"
            autoCorrect={false}
            autoComplete="current-password"
            textContentType="password"
            returnKeyType="go"
            onSubmitEditing={() => void onSubmit()}
          />
        )}
      />

      <View style={styles.optionsRow}>
        <Controller
          control={control}
          name="rememberMe"
          render={({ field }) => (
            <Checkbox
              label="Remember me"
              checked={field.value}
              onChange={field.onChange}
              disabled={isSubmitting}
            />
          )}
        />
        <Pressable
          accessibilityRole="link"
          onPress={handleForgotPassword}
          disabled={isSubmitting}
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
        title={isSubmitting ? 'Signing in' : 'Log in'}
        icon={LogIn}
        size="lg"
        fullWidth
        loading={isSubmitting}
        onPress={() => void onSubmit()}
      />
    </View>
  );
}

const employeeIdInput = {
  label: 'Employee ID',
  icon: IdCard,
  placeholder: 'e.g. WM-10482',
  autoCapitalize: 'characters',
  autoComplete: 'username',
  textContentType: 'username',
} as const;

/** Connected to the Urban ATC server: the work email or the employee ID. */
const workEmailInput = {
  label: 'Work Email or Employee ID',
  icon: Mail,
  placeholder: 'name@city.gov.in or WM-1001',
  autoCapitalize: 'none',
  autoComplete: 'email',
  textContentType: 'emailAddress',
  keyboardType: 'email-address',
} as const;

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
