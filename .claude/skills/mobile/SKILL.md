---
name: mobile
description: Build and ship mobile apps — React Native/Expo defaults, platform conventions, offline and sync, push notifications, permissions, secure storage, app store accounts, review guidelines, privacy labels, builds, OTA updates and staged rollouts. Use for any iOS/Android app work.
---

# Mobile apps

## Setup decisions (ask the PO)
- Native store apps vs. PWA (web app installable from the browser — cheapest, no store review,
  limited device features, weaker iOS push/background support).
- Platforms: iOS, Android, or both. Tablet support?
- Accounts: the PO must own the Apple Developer Program and Google Play Console accounts
  (in the company's name if it's a business — affects what users see as the publisher).

## Engineering rules
- Expo managed workflow + Expo Router + TypeScript; EAS Build profiles: development, preview,
  production.
- Secrets never in the app bundle (anything shipped to devices is public). The app talks to your
  backend; the backend holds secrets.
- Tokens in secure storage (Keychain/Keystore via `expo-secure-store`), never AsyncStorage.
- Ask for device permissions only when needed, with an explanation screen first.
- Offline: decide explicitly (none / read cache / full offline with sync & conflict rules).
- Follow platform conventions (navigation, back behaviour, safe areas, dynamic type, dark mode).
- Accessibility: labels for screen readers (VoiceOver/TalkBack), font scaling, contrast.
- Deep links / universal links configured and tested.
- Crash reporting (e.g. Sentry) and minimal privacy-respecting analytics.

## Store readiness checklist
- App icons, splash, screenshots, description, support URL, privacy policy URL.
- Apple privacy nutrition label and Google data safety form match actual data collection.
- In-app account deletion if users can create accounts.
- Sign in with Apple required on iOS if other third-party social logins are offered (check current
  guidelines).
- In-app purchases rules for digital goods (see `payments`).
- Test via TestFlight / Play internal testing with the PO before submission.
- Staged rollout for production; monitor crashes before 100%.

## Updates
OTA (EAS Update) for JavaScript/asset fixes within store rules; native changes require a new
store build. Keep a minimum supported app version and a forced-update path for breaking API changes.
