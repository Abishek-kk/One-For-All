import { MapPin, Navigation } from 'lucide-react-native';
import { Linking, Platform, StyleSheet, View } from 'react-native';

import { AppButton, AppCard, AppText } from '@/components/ui';
import { theme } from '@/theme';
import type { SiteLocation } from '@/types/tasks';

export interface SiteLocationCardProps {
  location: SiteLocation;
}

function directionsUrl({ latitude, longitude, label }: SiteLocation): string {
  const coords = `${latitude},${longitude}`;
  return Platform.OS === 'ios'
    ? `http://maps.apple.com/?daddr=${coords}&q=${encodeURIComponent(label)}`
    : `geo:${coords}?q=${coords}(${encodeURIComponent(label)})`;
}

/** Work-site location from the work order, with a shortcut to turn-by-turn directions. */
export function SiteLocationCard({ location }: SiteLocationCardProps) {
  return (
    <AppCard style={styles.card}>
      <View style={styles.row}>
        <MapPin size={theme.sizes.icon.md} color={theme.colors.primary} />
        <View style={styles.text}>
          <AppText variant="bodyStrong">{location.label}</AppText>
          <AppText variant="label" color="textSecondary">
            {location.address}
          </AppText>
        </View>
      </View>
      {location.latitude !== null && location.longitude !== null ? (
        <AppButton
          title="Directions"
          icon={Navigation}
          variant="secondary"
          size="sm"
          onPress={() => void Linking.openURL(directionsUrl(location))}
          style={styles.button}
        />
      ) : null}
    </AppCard>
  );
}

const styles = StyleSheet.create({
  card: {
    gap: theme.spacing.md,
  },
  row: {
    flexDirection: 'row',
    gap: theme.spacing.md,
  },
  text: {
    flex: 1,
    gap: theme.spacing.xxs,
  },
  button: {
    alignSelf: 'flex-start',
  },
});
