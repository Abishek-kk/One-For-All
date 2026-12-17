import type { TextStyle } from 'react-native';

export const fontWeights = {
  regular: '400',
  medium: '500',
  semibold: '600',
  bold: '700',
} as const satisfies Record<string, TextStyle['fontWeight']>;

/** Type scale. Line heights are set explicitly for consistent vertical rhythm. */
export const typography = {
  display: { fontSize: 28, lineHeight: 34, fontWeight: fontWeights.bold, letterSpacing: -0.3 },
  title: { fontSize: 22, lineHeight: 28, fontWeight: fontWeights.semibold, letterSpacing: -0.2 },
  heading: { fontSize: 18, lineHeight: 24, fontWeight: fontWeights.semibold },
  body: { fontSize: 16, lineHeight: 24, fontWeight: fontWeights.regular },
  bodyStrong: { fontSize: 16, lineHeight: 24, fontWeight: fontWeights.semibold },
  label: { fontSize: 14, lineHeight: 20, fontWeight: fontWeights.medium },
  caption: { fontSize: 12, lineHeight: 16, fontWeight: fontWeights.regular },
} as const satisfies Record<string, TextStyle>;

export type TypographyVariant = keyof typeof typography;
