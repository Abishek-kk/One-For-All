import { Landmark } from 'lucide-react-native';
import { StyleSheet, View } from 'react-native';

import { theme } from '@/theme';

export interface AppLogoProps {
  size?: 'md' | 'lg';
}

const TILE_SIZE = { md: 48, lg: 64 } as const;

/** Minimal brand mark: the app icon on a tinted tile. Decorative, hidden from screen readers. */
export function AppLogo({ size = 'lg' }: AppLogoProps) {
  const tile = TILE_SIZE[size];

  return (
    <View
      accessibilityElementsHidden
      importantForAccessibility="no-hide-descendants"
      style={[styles.tile, { width: tile, height: tile }]}
    >
      <Landmark
        size={size === 'lg' ? theme.sizes.icon.xl : theme.sizes.icon.lg}
        color={theme.colors.primary}
        strokeWidth={1.75}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  tile: {
    borderRadius: theme.radius.lg,
    backgroundColor: theme.colors.primarySubtle,
    alignItems: 'center',
    justifyContent: 'center',
  },
});
