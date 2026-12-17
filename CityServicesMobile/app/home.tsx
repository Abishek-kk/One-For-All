import { router, useLocalSearchParams } from 'expo-router';
import { LogOut } from 'lucide-react-native';
import { StyleSheet, View } from 'react-native';

import { AppHeader, ScreenContainer } from '@/components/layout';
import { AppButton, AppText } from '@/components/ui';
import { theme } from '@/theme';

/** TEMPORARY placeholder shown after sign-in. The Home dashboard is a later feature. */
export default function HomeScreen() {
  const { employeeId } = useLocalSearchParams<{ employeeId?: string }>();

  return (
    <ScreenContainer
      header={
        <AppHeader title="Home" subtitle={employeeId ? `Signed in as ${employeeId}` : undefined} />
      }
      contentStyle={styles.content}
    >
      <View style={styles.message}>
        <AppText variant="heading" align="center">
          You are signed in
        </AppText>
        <AppText variant="body" color="textSecondary" align="center">
          Your field operations workspace will appear here.
        </AppText>
      </View>

      <AppButton
        title="Sign out"
        variant="outline"
        icon={LogOut}
        onPress={() => router.replace('/login')}
      />
    </ScreenContainer>
  );
}

const styles = StyleSheet.create({
  content: {
    justifyContent: 'center',
    gap: theme.spacing.xl,
  },
  message: {
    gap: theme.spacing.sm,
  },
});
