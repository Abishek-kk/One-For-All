import { Image, StyleSheet, View } from 'react-native';

import { AppText } from '@/components/ui';
import { theme } from '@/theme';

export interface AvatarProps {
  name: string;
  photoUri?: string | null;
  size?: number;
}

const initialsOf = (name: string) =>
  name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? '')
    .join('');

/** Profile photo with an initials fallback. */
export function Avatar({ name, photoUri, size = 40 }: AvatarProps) {
  const frame = { width: size, height: size, borderRadius: size / 2 };
  if (photoUri) {
    return (
      <Image
        source={{ uri: photoUri }}
        style={[styles.base, frame]}
        accessibilityLabel={`Profile photo of ${name}`}
      />
    );
  }
  return (
    <View style={[styles.base, styles.initials, frame]} accessibilityLabel={name}>
      <AppText variant={size >= 64 ? 'title' : 'label'} color="primary" style={styles.initialsText}>
        {initialsOf(name)}
      </AppText>
    </View>
  );
}

const styles = StyleSheet.create({
  base: {
    backgroundColor: theme.colors.primarySubtle,
  },
  initials: {
    alignItems: 'center',
    justifyContent: 'center',
  },
  initialsText: {
    fontWeight: theme.fontWeights.bold,
  },
});
