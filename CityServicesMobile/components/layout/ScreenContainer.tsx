import type { ReactElement, ReactNode, Ref } from 'react';
import {
  KeyboardAvoidingView,
  Platform,
  ScrollView,
  StyleSheet,
  View,
  type RefreshControlProps,
  type ScrollViewInstance,
  type StyleProp,
  type ViewStyle,
} from 'react-native';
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
  /** Shift content above the on-screen keyboard. Use on screens with text inputs. */
  keyboardAvoiding?: boolean;
  /** Ref to the ScrollView when `scrollable` is set, e.g. to scroll to a field. */
  scrollRef?: Ref<ScrollViewInstance>;
  /** Pull-to-refresh control for scrollable screens. */
  refreshControl?: ReactElement<RefreshControlProps>;
}

export function ScreenContainer({
  children,
  scrollable = false,
  padded = true,
  background = 'background',
  edges = ['top', 'bottom', 'left', 'right'],
  header,
  contentStyle,
  keyboardAvoiding = false,
  scrollRef,
  refreshControl,
}: ScreenContainerProps) {
  const innerStyle = [styles.content, padded && styles.padded, contentStyle];

  const body = scrollable ? (
    <ScrollView
      ref={scrollRef}
      refreshControl={refreshControl}
      contentContainerStyle={[styles.scrollContent, innerStyle]}
      keyboardShouldPersistTaps="handled"
      keyboardDismissMode="interactive"
      showsVerticalScrollIndicator={false}
    >
      {children}
    </ScrollView>
  ) : (
    <View style={[styles.fill, innerStyle]}>{children}</View>
  );

  return (
    <SafeAreaView
      edges={edges}
      style={[styles.root, { backgroundColor: theme.colors[background] }]}
    >
      {header}
      {keyboardAvoiding ? (
        // Android resizes the window for the keyboard natively; iOS needs padding.
        <KeyboardAvoidingView
          style={styles.fill}
          behavior={Platform.OS === 'ios' ? 'padding' : undefined}
        >
          {body}
        </KeyboardAvoidingView>
      ) : (
        body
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
