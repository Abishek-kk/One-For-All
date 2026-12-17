import { router } from 'expo-router';
import { ArrowRight } from 'lucide-react-native';
import { StyleSheet, View } from 'react-native';

import { AppLogo } from '@/components/common';
import { ScreenContainer } from '@/components/layout';
import { AppButton, AppText, Divider } from '@/components/ui';
import { theme } from '@/theme';

export default function WelcomeScreen() {
  // Replace so the welcome screen is not kept in history behind the authenticated area.
  const handleGetStarted = () => router.replace('/login');

  return (
    <ScreenContainer scrollable contentStyle={styles.content}>
      <View style={styles.hero}>
        <View style={styles.mark}>
          <AppLogo size="lg" />
        </View>

        <AppText variant="display" accessibilityRole="header">
          City Services Coordination
        </AppText>

        <AppText variant="body" color="textSecondary" style={styles.message}>
          One place to coordinate the services that keep your city running. Stay informed, work
          together and respond with confidence.
        </AppText>
      </View>

      <View style={styles.footer}>
        <Divider spacing="none" />
        <AppButton
          title="Get started"
          icon={ArrowRight}
          iconPosition="right"
          fullWidth
          onPress={handleGetStarted}
        />
        <AppText variant="caption" color="textMuted" align="center">
          Version 1.0.0
        </AppText>
      </View>
    </ScreenContainer>
  );
}

const styles = StyleSheet.create({
  content: {
    justifyContent: 'space-between',
    paddingTop: theme.spacing.xxxl,
    paddingBottom: theme.spacing.xl,
    gap: theme.spacing.xxl,
  },
  hero: {
    gap: theme.spacing.lg,
  },
  mark: {
    marginBottom: theme.spacing.sm,
  },
  message: {
    maxWidth: 420,
  },
  footer: {
    gap: theme.spacing.lg,
  },
});
