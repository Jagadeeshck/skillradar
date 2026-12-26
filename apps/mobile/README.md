# @skillradar/mobile

Expo SDK 58 app (React Native 0.88, expo-router). Screens: sign in, sign up with role, profile, jobs list and detail, resume upload (job seekers only).

Create `apps/mobile/.env` (gitignored) with the `EXPO_PUBLIC_*` values from the root `.env.example`. On a physical device use your computer's LAN IP instead of `localhost`.

```
pnpm --filter @skillradar/mobile start
pnpm --filter @skillradar/mobile typecheck
pnpm --filter @skillradar/mobile test
```

There is no `metro.config.js`: Expo configures Metro for pnpm/npm workspaces automatically since SDK 52.
