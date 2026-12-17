import { router } from 'expo-router';
import { ShieldCheck } from 'lucide-react-native';
import { StyleSheet, View } from 'react-native';

import { LoginForm } from '@/components/auth/LoginForm';
import { AppLogo } from '@/components/common';
import { ScreenContainer } from '@/components/layout';
import { AppText } from '@/components/ui';
import { theme } from '@/theme';
import type { Technician } from '@/types/auth';

export default function LoginScreen() {
  const handleSuccess = ({ employeeId }: Technician) => {
    // Replace so the back gesture cannot return to the login form.
    router.replace({ pathname: '/home', params: { employeeId } });
  };

  return (
    <ScreenContainer scrollable keyboardAvoiding contentStyle={styles.content}>
      <View style={styles.brand}>
        <AppLogo size="md" />
        <AppText variant="bodyStrong" color="textSecondary">
          City Services Coordination
        </AppText>
      </View>

      <View style={styles.intro}>
        <AppText variant="display" accessibilityRole="header">
          Welcome Back
        </AppText>
        <AppText variant="body" color="textSecondary">
          Sign in to access your field operations.
        </AppText>
      </View>

      <LoginForm onSuccess={handleSuccess} />

      <View style={styles.footer}>
        <View style={styles.footerTitle}>
          <ShieldCheck size={theme.sizes.icon.sm} color={theme.colors.textMuted} />
          <AppText variant="caption" color="textMuted">
            Authorised field personnel only
          </AppText>
        </View>
        <AppText variant="caption" color="textMuted" align="center">
          Water Management · Roads & Traffic · Electricity · Waste Management
        </AppText>
      </View>
    </ScreenContainer>
  );
}

const styles = StyleSheet.create({
  content: {
    paddingTop: theme.spacing.xxl,
    paddingBottom: theme.spacing.xl,
  },
  brand: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: theme.spacing.md,
    marginBottom: theme.spacing.xxl,
  },
  intro: {
    gap: theme.spacing.xs,
    marginBottom: theme.spacing.xl,
  },
  footer: {
    marginTop: 'auto',
    paddingTop: theme.spacing.xxl,
    alignItems: 'center',
    gap: theme.spacing.xs,
  },
  footerTitle: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: theme.spacing.xs,
  },
});
