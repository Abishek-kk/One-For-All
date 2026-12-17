import { Crosshair, LocateFixed, MapPin, MapPinOff, RefreshCw } from 'lucide-react-native';
import type { ReactNode } from 'react';
import { Linking, Platform, StyleSheet, View } from 'react-native';

import { AppButton, AppText, Checkbox, FormField } from '@/components/ui';
import { LOCATION_ACCURACY_WARNING_M } from '@/constants/evidence';
import type { AddressStatus, LocationError, LocationStatus } from '@/hooks/useCurrentLocation';
import { theme } from '@/theme';
import type { CapturedLocation } from '@/types/evidence';
import { formatRelativeTime } from '@/utils/date';
import { formatAccuracy, formatCoordinates } from '@/utils/location';

import { LocationMapPreview } from './LocationMapPreview';

export interface LocationCaptureSectionProps {
  status: LocationStatus;
  location: CapturedLocation | null;
  addressStatus: AddressStatus;
  locationError: LocationError | null;
  verified: boolean;
  onVerifiedChange: (verified: boolean) => void;
  onRefresh: () => void;
  /** Android: ask the system to switch location services on. */
  onEnableServices: () => void;
  /** Validation error from the step. */
  error?: string;
  label?: string;
  optional?: boolean;
  helperText?: string;
}

const errorCopy: Record<LocationError['reason'], { title: string; body: string }> = {
  permission_denied: {
    title: 'Location access is off',
    body: 'Location is required to record where this report was made.',
  },
  services_disabled: {
    title: 'Location services are turned off',
    body: 'Turn on location (GPS) on your device, then try again.',
  },
  timeout: {
    title: 'Could not get a GPS fix',
    body: 'The signal is weak here. Move to an open area and try again.',
  },
  unavailable: {
    title: 'Location unavailable',
    body: 'Your device could not provide a location. Check GPS is enabled and try again.',
  },
};

export function LocationCaptureSection({
  status,
  location,
  addressStatus,
  locationError,
  verified,
  onVerifiedChange,
  onRefresh,
  onEnableServices,
  error,
  label = 'Location',
  optional = false,
  helperText,
}: LocationCaptureSectionProps) {
  return (
    <FormField label={label} error={error} optional={optional} helperText={helperText}>
      {status === 'locating' ? (
        <StatusPanel icon={<Crosshair size={theme.sizes.icon.lg} color={theme.colors.primary} />}>
          <AppText variant="bodyStrong">Getting your current location…</AppText>
          <AppText variant="label" color="textSecondary">
            This can take a few seconds. Stay outdoors for a stronger signal.
          </AppText>
        </StatusPanel>
      ) : status === 'error' && locationError ? (
        <LocationErrorPanel
          locationError={locationError}
          onRetry={onRefresh}
          onEnableServices={onEnableServices}
        />
      ) : status === 'ready' && location ? (
        <View style={styles.ready}>
          <LocationMapPreview location={location} />

          <View style={styles.details}>
            <DetailRow label="Coordinates">
              <AppText variant="bodyStrong" selectable>
                {formatCoordinates(location.latitude, location.longitude)}
              </AppText>
              <AppText variant="caption" color="textMuted">
                {location.accuracy !== null
                  ? `Accuracy ${formatAccuracy(location.accuracy)} · `
                  : ''}
                Captured {formatRelativeTime(location.capturedAt).toLowerCase()}
              </AppText>
              {location.accuracy !== null && location.accuracy > LOCATION_ACCURACY_WARNING_M ? (
                <AppText variant="caption" color="warning">
                  Low accuracy. Refresh for a more precise position.
                </AppText>
              ) : null}
            </DetailRow>

            <DetailRow label="Address">
              {addressStatus === 'loading' ? (
                <AppText variant="body" color="textMuted">
                  Looking up address…
                </AppText>
              ) : location.address ? (
                <AppText variant="body">{location.address}</AppText>
              ) : (
                <AppText variant="body" color="textMuted">
                  No address found for this position. The coordinates will be used.
                </AppText>
              )}
            </DetailRow>
          </View>

          <AppButton
            title="Refresh Location"
            icon={RefreshCw}
            variant="outline"
            fullWidth
            onPress={onRefresh}
          />

          <View style={[styles.verify, verified && styles.verifyDone]}>
            <Checkbox
              label="I confirm this location is correct"
              checked={verified}
              onChange={onVerifiedChange}
            />
          </View>
        </View>
      ) : (
        <StatusPanel icon={<MapPin size={theme.sizes.icon.lg} color={theme.colors.textMuted} />}>
          <AppText variant="label" color="textSecondary">
            Your location has not been captured yet.
          </AppText>
          <AppButton
            title="Get Current Location"
            icon={LocateFixed}
            variant="secondary"
            onPress={onRefresh}
          />
        </StatusPanel>
      )}
    </FormField>
  );
}

function LocationErrorPanel({
  locationError,
  onRetry,
  onEnableServices,
}: {
  locationError: LocationError;
  onRetry: () => void;
  onEnableServices: () => void;
}) {
  const copy = errorCopy[locationError.reason];
  const needsSettings = locationError.reason === 'permission_denied' && !locationError.canAskAgain;
  const canEnableInApp = locationError.reason === 'services_disabled' && Platform.OS === 'android';

  return (
    <StatusPanel
      tone="error"
      icon={<MapPinOff size={theme.sizes.icon.lg} color={theme.colors.error} />}
    >
      <AppText variant="bodyStrong" accessibilityRole="alert">
        {copy.title}
      </AppText>
      <AppText variant="label" color="textSecondary">
        {needsSettings ? `${copy.body} Allow location access in Settings.` : copy.body}
      </AppText>
      <View style={styles.errorActions}>
        {needsSettings ? (
          <AppButton title="Open Settings" size="sm" onPress={() => void Linking.openSettings()} />
        ) : canEnableInApp ? (
          <AppButton title="Turn On Location" size="sm" onPress={onEnableServices} />
        ) : null}
        <AppButton
          title={
            locationError.reason === 'permission_denied' && !needsSettings
              ? 'Allow Access'
              : 'Try Again'
          }
          size="sm"
          variant={needsSettings || canEnableInApp ? 'outline' : 'primary'}
          onPress={onRetry}
        />
      </View>
    </StatusPanel>
  );
}

function StatusPanel({
  icon,
  tone = 'neutral',
  children,
}: {
  icon: ReactNode;
  tone?: 'neutral' | 'error';
  children: ReactNode;
}) {
  return (
    <View style={[styles.panel, tone === 'error' && styles.panelError]}>
      {icon}
      <View style={styles.panelBody}>{children}</View>
    </View>
  );
}

function DetailRow({ label, children }: { label: string; children: ReactNode }) {
  return (
    <View style={styles.detailRow}>
      <AppText variant="caption" color="textMuted">
        {label}
      </AppText>
      {children}
    </View>
  );
}

const styles = StyleSheet.create({
  panel: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: theme.spacing.md,
    padding: theme.spacing.lg,
    borderRadius: theme.radius.md,
    borderWidth: theme.sizes.borderWidth,
    borderColor: theme.colors.border,
    backgroundColor: theme.colors.surface,
  },
  panelError: {
    borderColor: theme.colors.errorSubtle,
    backgroundColor: theme.colors.errorSubtle,
  },
  panelBody: {
    flex: 1,
    gap: theme.spacing.sm,
    alignItems: 'flex-start',
  },
  errorActions: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: theme.spacing.sm,
    marginTop: theme.spacing.xs,
  },
  ready: {
    gap: theme.spacing.md,
  },
  details: {
    gap: theme.spacing.md,
    padding: theme.spacing.lg,
    borderRadius: theme.radius.md,
    borderWidth: theme.sizes.borderWidth,
    borderColor: theme.colors.border,
    backgroundColor: theme.colors.surface,
  },
  detailRow: {
    gap: theme.spacing.xxs,
  },
  verify: {
    paddingHorizontal: theme.spacing.md,
    borderRadius: theme.radius.md,
    borderWidth: theme.sizes.borderWidth,
    borderColor: theme.colors.borderStrong,
    backgroundColor: theme.colors.surface,
  },
  verifyDone: {
    borderColor: theme.colors.success,
    backgroundColor: theme.colors.successSubtle,
  },
});
