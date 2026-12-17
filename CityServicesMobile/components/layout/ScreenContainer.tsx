import type { ReactNode } from 'react';
import { ScrollView, StyleSheet, View, type StyleProp, type ViewStyle } from 'react-native';
import { SafeAreaView, type Edge } from 'react-native-safe-area-context';

import { theme, type ColorToken } from '@/theme';

export interface ScreenContainerProps {
  children: ReactNode;
  /** Wrap content in a ScrollView. Use for screens whose content may exceed the viewport. */
  scrollable?: boolean;
  /** Apply the standard horizontal screen margin. */
  padded?: boolean;
  background?: ColorToken;
  /** Safe-area edges to respect. Omit 'top' when a header already handles it. */
  edges?: Edge[];
  /** Optional element rendered above the content, outside the scroll area. */
  header?: ReactNode;
  contentStyle?: StyleProp<ViewStyle>;
}

export function ScreenContainer({
  children,
  scrollable = false,
  padded = true,
  background = 'background',
  edges = ['top', 'bottom', 'left', 'right'],
  header,
  contentStyle,
}: ScreenContainerProps) {
  const innerStyle = [styles.content, padded && styles.padded, contentStyle];

  return (
    <SafeAreaView
      edges={edges}
      style={[styles.root, { backgroundColor: theme.colors[background] }]}
    >
      {header}
      {scrollable ? (
        <ScrollView
          contentContainerStyle={[styles.scrollContent, innerStyle]}
          keyboardShouldPersistTaps="handled"
          showsVerticalScrollIndicator={false}
        >
          {children}
        </ScrollView>
      ) : (
        <View style={[styles.fill, innerStyle]}>{children}</View>
      )}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  root: {
    flex: 1,
  },
  fill: {
    flex: 1,
  },
  scrollContent: {
    flexGrow: 1,
  },
  content: {
    width: '100%',
    maxWidth: theme.sizes.maxContentWidth,
    alignSelf: 'center',
  },
  padded: {
    paddingHorizontal: theme.screenPadding,
  },
});
