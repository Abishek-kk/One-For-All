import { router } from 'expo-router';
import { LogOut, UserRound } from 'lucide-react-native';
import { StyleSheet, View } from 'react-native';

import { ComingSoon } from '@/components/common';
import { AppHeader, ScreenContainer } from '@/components/layout';
import { AppButton } from '@/components/ui';
import { mockTechnician } from '@/services/mock/dashboardData';
import { theme } from '@/theme';

/** TEMPORARY placeholder. Profile details are a future feature; sign out is kept from Feature 01. */
export default function ProfileScreen() {
  return (
    <ScreenContainer edges={['top', 'left', 'right']} header={<AppHeader title="Profile" />}>
      <ComingSoon
        icon={UserRound}
        title={mockTechnician.name}
        message={`${mockTechnician.department} · ${mockTechnician.employeeId}\nProfile details will be available in an upcoming update.`}
      />
      <View style={styles.actions}>
        <AppButton
          title="Sign out"
          variant="outline"
          icon={LogOut}
          fullWidth
          onPress={() => router.replace('/login')}
        />
      </View>
    </ScreenContainer>
  );
}

const styles = StyleSheet.create({
  actions: {
    paddingBottom: theme.spacing.xl,
  },
});
