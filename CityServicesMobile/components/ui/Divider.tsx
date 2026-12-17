import { StyleSheet, View, type StyleProp, type ViewStyle } from 'react-native';

import { theme, type SpacingToken } from '@/theme';

export interface DividerProps {
  orientation?: 'horizontal' | 'vertical';
  /** Space applied on both sides of the divider. */
  spacing?: SpacingToken;
  style?: StyleProp<ViewStyle>;
}

export function Divider({ orientation = 'horizontal', spacing = 'none', style }: DividerProps) {
  const gap = theme.spacing[spacing];
  const isHorizontal = orientation === 'horizontal';

  return (
    <View
      accessibilityElementsHidden
      importantForAccessibility="no"
      style={[
        styles.base,
        isHorizontal
          ? { height: StyleSheet.hairlineWidth, alignSelf: 'stretch', marginVertical: gap }
          : { width: StyleSheet.hairlineWidth, alignSelf: 'stretch', marginHorizontal: gap },
        style,
      ]}
    />
  );
}

const styles = StyleSheet.create({
  base: {
    backgroundColor: theme.colors.borderStrong,
  },
});
