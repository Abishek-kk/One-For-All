/**
 * Raw colour palette and semantic colour roles.
 * Components should consume the semantic `colors` object, never the palette directly.
 */
const palette = {
  blue900: '#0F2A4A',
  blue700: '#1B4B82',
  blue600: '#225A9B',
  blue100: '#E3ECF7',
  blue50: '#F1F5FB',

  teal700: '#0F6E6E',
  teal100: '#DDF0EF',

  slate900: '#111827',
  slate700: '#374151',
  slate500: '#6B7280',
  slate300: '#D1D5DB',
  slate200: '#E5E7EB',
  slate100: '#F3F4F6',
  slate50: '#F8F9FB',

  white: '#FFFFFF',

  green700: '#15803D',
  green50: '#ECFDF3',
  amber700: '#B45309',
  amber50: '#FFFAEB',
  red700: '#B42318',
  red50: '#FEF3F2',
} as const;

export const colors = {
  primary: palette.blue700,
  primaryPressed: palette.blue900,
  primarySubtle: palette.blue100,
  onPrimary: palette.white,

  secondary: palette.teal700,
  secondarySubtle: palette.teal100,
  onSecondary: palette.white,

  background: palette.slate50,
  surface: palette.white,
  surfaceMuted: palette.slate100,

  textPrimary: palette.slate900,
  textSecondary: palette.slate700,
  textMuted: palette.slate500,
  textInverse: palette.white,

  border: palette.slate200,
  borderStrong: palette.slate300,

  success: palette.green700,
  successSubtle: palette.green50,
  warning: palette.amber700,
  warningSubtle: palette.amber50,
  error: palette.red700,
  errorSubtle: palette.red50,

  disabled: palette.slate300,
  onDisabled: palette.slate500,
} as const;

export type ColorToken = keyof typeof colors;
