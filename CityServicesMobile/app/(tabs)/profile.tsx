import { useQueryClient } from '@tanstack/react-query';
import Constants from 'expo-constants';
import { Camera, LogOut, RotateCcw, Trash2 } from 'lucide-react-native';
import { useState } from 'react';
import { Alert, StyleSheet, View } from 'react-native';

import { Avatar, DepartmentTag, SampleDataNotice, Section } from '@/components/common';
import { ScreenContainer } from '@/components/layout';
import { AppButton, AppText, ChoiceChip, Divider, InfoRow, ToggleRow } from '@/components/ui';
import { languageOptions } from '@/constants/translations';
import { useResetDemoData } from '@/hooks/queries';
import { useTechnician } from '@/hooks/useTechnician';
import { useTranslation } from '@/hooks/useTranslation';
import { requestDeviceAlertPermission, sendTestDeviceAlert } from '@/services/deviceNotifications';
import { pickPhotos } from '@/services/photoService';
import { useAppStore } from '@/store/appStore';
import { useAuthStore } from '@/store/authStore';
import { theme } from '@/theme';
import type { NotificationPreferences } from '@/types/settings';

const AVATAR_SIZE = 88;

const preferenceRows: {
  key: Exclude<keyof NotificationPreferences, 'deviceAlerts'>;
  label: string;
  description: string;
}[] = [
  { key: 'taskAssignments', label: 'Task assignments', description: 'New work assigned to you.' },
  {
    key: 'planUpdates',
    label: 'Action plan updates',
    description: 'Approvals, changes and re-planning.',
  },
  {
    key: 'verificationRequests',
    label: 'Verification requests',
    description: 'Requests to check site conditions.',
  },
  {
    key: 'scheduleChanges',
    label: 'Schedule changes',
    description: 'Changes to timing of your work.',
  },
];

export default function ProfileScreen() {
  const technician = useTechnician();
  const { t, departmentName, language } = useTranslation();
  const queryClient = useQueryClient();
  const signOut = useAuthStore((state) => state.signOut);
  const resetDemoData = useResetDemoData();

  const photoUri = useAppStore((state) => state.profilePhotoUri);
  const setPhotoUri = useAppStore((state) => state.setProfilePhotoUri);
  const setLanguage = useAppStore((state) => state.setLanguage);
  const preferences = useAppStore((state) => state.notificationPreferences);
  const setPreference = useAppStore((state) => state.setNotificationPreference);

  const [photoMessage, setPhotoMessage] = useState<string | null>(null);
  const [alertMessage, setAlertMessage] = useState<string | null>(null);
  const [requestingAlerts, setRequestingAlerts] = useState(false);

  const changePhoto = async () => {
    setPhotoMessage(null);
    const result = await pickPhotos(1);
    if (result.status === 'ok') {
      if (result.photos[0]) setPhotoUri(result.photos[0].uri);
      else setPhotoMessage(result.rejected[0] ?? 'That image could not be used.');
    } else if (result.status === 'permission_denied') {
      setPhotoMessage('Allow photo access in your device settings to choose a profile photo.');
    } else if (result.status === 'error') {
      setPhotoMessage(result.message);
    }
  };

  const toggleDeviceAlerts = async (enabled: boolean) => {
    setAlertMessage(null);
    if (!enabled) {
      setPreference('deviceAlerts', false);
      return;
    }
    setRequestingAlerts(true);
    const permission = await requestDeviceAlertPermission();
    setRequestingAlerts(false);
    if (permission === 'granted') {
      setPreference('deviceAlerts', true);
      const sent = await sendTestDeviceAlert();
      setAlertMessage(sent ? 'A test alert was sent to this device.' : null);
    } else if (permission === 'denied') {
      setAlertMessage('Notifications are blocked. Allow them in your device settings.');
    } else {
      setAlertMessage('Device alerts are not available on this device.');
    }
  };

  const confirmReset = () =>
    Alert.alert(
      'Reset sample data?',
      'Tasks, reports, verifications and notifications return to their original sample state. Your settings are kept.',
      [
        { text: t('action.cancel'), style: 'cancel' },
        { text: 'Reset', style: 'destructive', onPress: () => resetDemoData.mutate() },
      ],
    );

  const confirmLogout = () =>
    Alert.alert('Log out?', 'You will need your Employee ID and password to sign in again.', [
      { text: t('action.cancel'), style: 'cancel' },
      {
        text: t('action.logout'),
        style: 'destructive',
        onPress: () => {
          signOut();
          // The protected routes unmount on sign-out; drop the cached data with them.
          queryClient.clear();
        },
      },
    ]);

  const version = Constants.expoConfig?.version ?? '1.0.0';

  return (
    <ScreenContainer scrollable edges={['top', 'left', 'right']} contentStyle={styles.content}>
      <AppText variant="display" accessibilityRole="header">
        {t('tab.profile')}
      </AppText>

      <View style={styles.identity}>
        <Avatar name={technician.name} photoUri={photoUri} size={AVATAR_SIZE} />
        <View style={styles.identityText}>
          <AppText variant="title">{technician.name}</AppText>
          <AppText variant="label" color="textSecondary">
            {technician.designation}
          </AppText>
          <DepartmentTag department={technician.department} highlighted />
        </View>
      </View>
      <View style={styles.photoActions}>
        <AppButton
          title={t('profile.changePhoto')}
          variant="outline"
          size="sm"
          icon={Camera}
          onPress={() => void changePhoto()}
        />
        {photoUri ? (
          <AppButton
            title="Remove"
            variant="ghost"
            size="sm"
            icon={Trash2}
            onPress={() => setPhotoUri(null)}
          />
        ) : null}
      </View>
      {photoMessage ? (
        <AppText variant="label" color="error" accessibilityRole="alert">
          {photoMessage}
        </AppText>
      ) : null}

      <Section title={t('profile.contact')}>
        <InfoRow label={t('profile.employeeId')} value={technician.employeeId} />
        <Divider />
        <InfoRow label={t('profile.department')} value={departmentName(technician.department)} />
        <Divider />
        <InfoRow label={t('profile.designation')} value={technician.designation} />
        <Divider />
        <InfoRow label={t('profile.zone')} value={technician.zone} />
        <Divider />
        <InfoRow label={t('profile.phone')} value={technician.phone} />
        <Divider />
        <InfoRow label={t('profile.email')} value={technician.email} stacked />
        <Divider />
        <InfoRow label={t('profile.supervisor')} value={technician.supervisor} />
      </Section>

      <Section title={t('profile.language')}>
        <View style={styles.chips} accessibilityRole="radiogroup" accessibilityLabel="App language">
          {languageOptions.map((option) => (
            <ChoiceChip
              key={option.value}
              label={
                option.value === 'en' ? option.label : `${option.nativeLabel} (${option.label})`
              }
              selected={language === option.value}
              onPress={() => setLanguage(option.value)}
            />
          ))}
        </View>
        {language === 'ta' ? (
          <AppText variant="caption" color="textSecondary">
            Tamil translation is a draft and covers the main navigation and labels. Other text is
            shown in English.
          </AppText>
        ) : null}
      </Section>

      <Section title={t('profile.notifications')}>
        {preferenceRows.map((row) => (
          <ToggleRow
            key={row.key}
            label={row.label}
            description={row.description}
            value={preferences[row.key]}
            onChange={(value) => setPreference(row.key, value)}
          />
        ))}
        <Divider />
        <ToggleRow
          label="Alerts on this device"
          description="Show device notifications. Uses local notifications until the city notification service is connected."
          value={preferences.deviceAlerts}
          onChange={(value) => void toggleDeviceAlerts(value)}
          disabled={requestingAlerts}
        />
        {alertMessage ? (
          <AppText variant="caption" color="textSecondary" accessibilityRole="alert">
            {alertMessage}
          </AppText>
        ) : null}
        <AppText variant="caption" color="textMuted">
          Preferences are saved on this device.
        </AppText>
      </Section>

      <Section title={t('profile.appInfo')}>
        <InfoRow label="App" value="Urban ATC — Technician" />
        <Divider />
        <InfoRow label="Version" value={version} />
        <Divider />
        <InfoRow label="Data source" value="Sample data (offline demo)" />
        <SampleDataNotice message="This build runs on sample data stored on this device. No information is sent to city systems." />
        <AppButton
          title="Reset Sample Data"
          variant="outline"
          icon={RotateCcw}
          loading={resetDemoData.isPending}
          onPress={confirmReset}
          fullWidth
        />
        {resetDemoData.isSuccess ? (
          <AppText variant="caption" color="success" accessibilityRole="alert">
            Sample data has been reset.
          </AppText>
        ) : null}
      </Section>

      <AppButton
        title={t('action.logout')}
        variant="secondary"
        icon={LogOut}
        onPress={confirmLogout}
        fullWidth
      />
    </ScreenContainer>
  );
}

const styles = StyleSheet.create({
  content: {
    gap: theme.spacing.lg,
    paddingTop: theme.spacing.xl,
    paddingBottom: theme.spacing.xxl,
  },
  identity: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: theme.spacing.lg,
  },
  identityText: {
    flex: 1,
    gap: theme.spacing.xs,
    alignItems: 'flex-start',
  },
  photoActions: {
    flexDirection: 'row',
    gap: theme.spacing.sm,
  },
  chips: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: theme.spacing.sm,
  },
});
