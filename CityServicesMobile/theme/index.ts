import { colors } from '@/constants/colors';
import { radius, screenPadding, sizes, spacing } from '@/constants/spacing';
import { fontWeights, typography } from '@/constants/typography';

/** Single entry point for all design tokens. */
export const theme = {
  colors,
  spacing,
  screenPadding,
  radius,
  sizes,
  typography,
  fontWeights,
} as const;

export type Theme = typeof theme;

export type { ColorToken } from '@/constants/colors';
export type { RadiusToken, SpacingToken } from '@/constants/spacing';
export type { TypographyVariant } from '@/constants/typography';
