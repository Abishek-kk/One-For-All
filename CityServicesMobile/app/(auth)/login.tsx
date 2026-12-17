import { ShieldCheck } from 'lucide-react-native';
import { useState } from 'react';
import { StyleSheet, View } from 'react-native';

import { DemoAccounts } from '@/components/auth/DemoAccounts';
import { LoginForm } from '@/components/auth/LoginForm';
import { AppLogo } from '@/components/common';
import { ScreenContainer } from '@/components/layout';
import { AppText } from '@/components/ui';
import { isServerConfigured } from '@/services/server/config';
import { theme } from '@/theme';

export default function LoginScreen() {
  const [preset, setPreset] = useState<{ employeeId: string; key: number }>();
  console.log('[diag] login render'); // TEMP DIAG

  return (
    <ScreenContainer scrollable keyboardAvoiding contentStyle={styles.content}>
      <View style={styles.brand}>
        <AppLogo size="md" />
        <View>
          <AppText variant="bodyStrong">Urban ATC</AppText>
          <AppText variant="caption" color="textSecondary">
            City Services Coordination
          </AppText>
        </View>
      </View>

      <View style={styles.intro}>
        <AppText variant="display" accessibilityRole="header">
          Welcome Back
        </AppText>
        <AppText variant="body" color="textSecondary">
          Sign in to access your field operations.
        </AppText>
      </View>

      <LoginForm employeeIdPreset={preset} />

      {isServerConfigured ? null : (
        <View style={styles.demo}>
          <DemoAccounts onSelect={(employeeId) => setPreset({ employeeId, key: Date.now() })} />
        </View>
      )}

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
  demo: {
    marginTop: theme.spacing.xl,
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
