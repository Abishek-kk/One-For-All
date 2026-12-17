import { ArrowRight, Landmark } from 'lucide-react-native';
import { Alert, StyleSheet, View } from 'react-native';

import { ScreenContainer } from '@/components/layout';
import { AppButton, AppText, Divider } from '@/components/ui';
import { theme } from '@/theme';

export default function WelcomeScreen() {
  const handleGetStarted = () => {
    Alert.alert('City Services Coordination', 'More features are on the way.');
  };

  return (
    <ScreenContainer scrollable contentStyle={styles.content}>
      <View style={styles.hero}>
        <View style={styles.mark} accessibilityElementsHidden importantForAccessibility="no">
          <Landmark size={theme.sizes.icon.xl} color={theme.colors.primary} strokeWidth={1.75} />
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
    width: 64,
    height: 64,
    borderRadius: theme.radius.lg,
    backgroundColor: theme.colors.primarySubtle,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: theme.spacing.sm,
  },
  message: {
    maxWidth: 420,
  },
  footer: {
    gap: theme.spacing.lg,
  },
});
