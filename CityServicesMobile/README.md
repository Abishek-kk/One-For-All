# City Services Coordination — Mobile

React Native app built with Expo (SDK 58), TypeScript and Expo Router.

## Getting started

```bash
npm install
npm start          # starts the Expo dev server; scan the QR code with Expo Go
npm run android    # opens on a connected Android device or emulator
npm run ios        # opens on the iOS simulator (macOS only)
```

## Scripts

| Script              | Purpose                                   |
| ------------------- | ----------------------------------------- |
| `npm start`         | Start the Expo dev server                 |
| `npm run typecheck` | Type-check the project with `tsc`         |
| `npm run lint`      | Lint with ESLint (Expo config + Prettier) |
| `npm run format`    | Format all files with Prettier            |

## Project structure

```
app/                 Expo Router routes (file-based navigation)
  _layout.tsx        Root stack layout
  index.tsx          Welcome screen
assets/              images, icons, fonts
components/
  ui/                AppText, AppButton, AppCard, Divider
  layout/            ScreenContainer, AppHeader
  common/            LoadingIndicator
constants/           Design tokens: colors, spacing/radius/sizes, typography
theme/               Single entry point that re-exports all tokens
hooks/               Shared React hooks
services/            External integrations (API clients, etc.)
store/               App state
types/               Shared TypeScript types
utils/               Pure helper functions
```

## Conventions

- Import with the `@/` alias, e.g. `import { theme } from '@/theme'`.
- Components read colours, spacing and type from `theme`; avoid hard-coded values.
- Use the semantic colour roles in `constants/colors.ts` (`primary`, `textMuted`, `error`, ...),
  not the raw palette.
- Add a screen by creating a file in `app/`; Expo Router registers the route automatically.
