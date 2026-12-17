/** 4-point spacing scale. */
export const spacing = {
  none: 0,
  xxs: 2,
  xs: 4,
  sm: 8,
  md: 12,
  lg: 16,
  xl: 24,
  xxl: 32,
  xxxl: 48,
} as const;

/** Horizontal margin applied to screen content. */
export const screenPadding = spacing.xl;

export const radius = {
  none: 0,
  sm: 4,
  md: 8,
  lg: 12,
  full: 999,
} as const;

export const sizes = {
  /** Minimum touch target recommended by Apple HIG and Material guidelines. */
  touchTarget: 48,
  buttonHeight: {
    sm: 40,
    md: 48,
    lg: 56,
  },
  headerHeight: 56,
  icon: {
    sm: 16,
    md: 20,
    lg: 24,
    xl: 32,
  },
  borderWidth: 1,
  /** Content width cap so layouts stay readable on tablets. */
  maxContentWidth: 560,
} as const;

export type SpacingToken = keyof typeof spacing;
export type RadiusToken = keyof typeof radius;
