import { Image, StyleSheet, View } from 'react-native';

import { theme } from '@/theme';

export interface PhotoThumbnailsProps {
  uris: string[];
  /** Spoken label for each photo, e.g. "Progress photo". */
  label: string;
  size?: number;
}

/** A wrapping row of small photo thumbnails for already-submitted evidence. */
export function PhotoThumbnails({ uris, label, size = 56 }: PhotoThumbnailsProps) {
  if (uris.length === 0) return null;
  return (
    <View style={styles.row}>
      {uris.map((uri, index) => (
        <Image
          key={uri}
          source={{ uri }}
          style={[styles.photo, { width: size, height: size }]}
          accessibilityLabel={`${label} ${index + 1} of ${uris.length}`}
        />
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  row: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: theme.spacing.sm,
    marginVertical: theme.spacing.xs,
  },
  photo: {
    borderRadius: theme.radius.sm,
    backgroundColor: theme.colors.surfaceMuted,
  },
});
