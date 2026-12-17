import { StyleSheet, View } from 'react-native';
import MapView, { Circle, Marker } from 'react-native-maps';

import { theme } from '@/theme';
import type { CapturedLocation } from '@/types/evidence';

export interface LocationMapPreviewProps {
  location: CapturedLocation;
  height?: number;
}

/** Roughly 250 m across: close enough to recognise the street. */
const REGION_DELTA = 0.0025;

/** Interactive map (pan and zoom) centred on the captured position. */
export function LocationMapPreview({ location, height = 200 }: LocationMapPreviewProps) {
  const { latitude, longitude, accuracy } = location;

  return (
    <View style={[styles.frame, { height }]}>
      <MapView
        // Re-centre whenever a new fix is captured.
        key={location.capturedAt}
        style={StyleSheet.absoluteFill}
        initialRegion={{
          latitude,
          longitude,
          latitudeDelta: REGION_DELTA,
          longitudeDelta: REGION_DELTA,
        }}
        pitchEnabled={false}
        rotateEnabled={false}
        toolbarEnabled={false}
        loadingEnabled
        loadingIndicatorColor={theme.colors.primary}
        accessibilityLabel="Map showing the captured location"
      >
        {accuracy !== null ? (
          <Circle
            center={{ latitude, longitude }}
            radius={accuracy}
            strokeWidth={1}
            strokeColor="rgba(27, 75, 130, 0.5)"
            fillColor="rgba(27, 75, 130, 0.12)"
          />
        ) : null}
        <Marker coordinate={{ latitude, longitude }} pinColor={theme.colors.primary} />
      </MapView>
    </View>
  );
}

const styles = StyleSheet.create({
  frame: {
    borderRadius: theme.radius.md,
    overflow: 'hidden',
    borderWidth: theme.sizes.borderWidth,
    borderColor: theme.colors.border,
    backgroundColor: theme.colors.surfaceMuted,
  },
});
