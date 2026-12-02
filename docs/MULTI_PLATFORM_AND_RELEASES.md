# Multi-platform product and release architecture

## Product targets

| Target | Technology | Distribution |
|---|---|---|
| Website | Next.js static web application | Vercel or equivalent HTTPS hosting |
| Android phone/tablet | Capacitor + Android native project | Google Play |
| iPhone/iPad | Capacitor + iOS native project | Apple App Store |
| macOS | Tauri 2 | Signed, notarized DMG/app; direct download or Mac App Store |
| Windows | Tauri 2 | Signed MSI/NSIS installer; direct download or Microsoft Store |

The web frontend is the shared product UI. Capacitor and Tauri provide platform shells and native integration; they do not create six separately maintained frontends. Layouts must remain responsive and be tested at phone, tablet, laptop and desktop breakpoints.

## Architecture and service boundaries

- Web/mobile/desktop clients call the same versioned HTTPS FastAPI service.
- Authentication, authorization, prediction history, subscriptions and user data remain server-side. Do not put database credentials or provider secrets in a client build.
- The API must be deployed independently from the static frontend, with TLS, managed PostgreSQL, backups, monitoring, rate limiting and production CORS allowlists.
- Native platform capabilities (push notifications, share, deep links, secure storage and app lifecycle) are added through Capacitor/Tauri plugins behind small platform adapters.
- Store credentials, signing keys and API secrets are GitHub Actions secrets, never committed.

## Update policy: three independent release channels

### Website
A deployment to the production web host updates the website for all visitors. Use immutable hashed assets, HTTPS and CDN caching. Roll back by redeploying the previous known-good web build.

### Android and iOS
Native binaries are distributed through Google Play and the Apple App Store. A new binary is required when native code, permissions, plugins, entitlements or store metadata change. Store review and staged rollout controls apply.

The shared web UI can be deployed independently, but the current mobile build bundles the web assets. Therefore ordinary UI changes also require a new mobile build/store release until a reviewed remote-content strategy is adopted. Do not silently download executable code to bypass store review. The in-app version check uses `public/app-version.json` and configured store URLs to direct users to the official update.

For Android, use Play Console internal testing, closed testing, staged rollout and halt/rollback controls. For iOS, use TestFlight, phased release and App Store Connect release controls.

### macOS and Windows
Tauri's updater distributes signed update bundles and a signed update manifest. The updater public key is embedded in the app; the private signing key exists only in CI secrets. A desktop release must be signed (and macOS notarized) before public distribution. Never ship an unsigned update manifest as trusted.

## Release lifecycle

1. Merge reviewed code into `main`; CI runs backend/PostgreSQL tests and frontend production build.
2. Create a semantic version tag such as `v1.2.0`.
3. Release workflow builds web assets, Android/iOS packages and Tauri bundles.
4. Attach build artifacts and release notes to a GitHub Release.
5. Deploy the web build to the configured production host.
6. Upload signed Android/iOS builds to Play Console/App Store Connect.
7. Publish signed Tauri updater artifacts and manifest.
8. Start with internal testers, then staged rollout; monitor crashes, API errors, latency and prediction quality.
9. Pause or roll back a bad release. Keep API changes backward-compatible for at least the supported client window.

## Required repository / hosting configuration

### GitHub Actions variables
- `ENABLE_PRODUCTION_DEPLOY=true`: explicitly enable the Vercel production deployment workflow after Vercel and API hosting are configured. It remains disabled by default.
- `API_BASE_URL`: public HTTPS FastAPI base URL, e.g. `https://api.example.com`.
- `WEB_DEPLOY_PROVIDER`: chosen web deployment provider (currently Vercel workflow template).
- `VERCEL_ORG_ID`, `VERCEL_PROJECT_ID`: Vercel project identifiers (secrets if preferred).

### GitHub Actions secrets
- `VERCEL_TOKEN`: production web deployment.
- `TAURI_SIGNING_PRIVATE_KEY` and `TAURI_SIGNING_PRIVATE_KEY_PASSWORD`: desktop update signing.
- `TAURI_UPDATER_PUBLIC_KEY`: matching public key, inserted into the Tauri bundle config during CI.
- Android signing keystore and passwords: `ANDROID_KEYSTORE_BASE64`, `ANDROID_KEYSTORE_PASSWORD`, `ANDROID_KEY_ALIAS`, `ANDROID_KEY_PASSWORD`.
- iOS distribution certificate/profile secrets: `IOS_DISTRIBUTION_CERTIFICATE_BASE64`, `IOS_DISTRIBUTION_CERTIFICATE_PASSWORD`, `IOS_PROVISIONING_PROFILE_BASE64`, `IOS_PROVISIONING_PROFILE_NAME`, `IOS_KEYCHAIN_PASSWORD`, and `APPLE_TEAM_ID`. Set Actions variable `ENABLE_IOS_STORE_BUILD=true` to enable the signed IPA archive job. Upload the resulting IPA to App Store Connect for review; store submission is not automatic.
- Apple Developer Program and Google Play developer accounts are required for store publication.

The API release metadata endpoint is `GET /api/v1/app/release`. Set `RELEASE_VERSION`, `MINIMUM_MOBILE_VERSION`, `ANDROID_STORE_URL`, `IOS_STORE_URL` and `RELEASE_NOTES_URL` in the API hosting environment. The mobile shell compares its installed binary version with this server-controlled metadata and directs users to the appropriate official store when a newer binary is available. For a forced security/compatibility update, raise `MINIMUM_MOBILE_VERSION`.

The desktop app checks the signed Tauri updater manifest from the GitHub Release and offers an in-app install/restart action. Its private signing key stays in CI; the corresponding public key is embedded in the application.

The Android release job requires the Android keystore secrets and produces a signed AAB. The iOS simulator job is for QA; the optional signed iOS App Store archive is enabled only when `ENABLE_IOS_STORE_BUILD=true` and its Apple signing secrets are supplied. The workflows deliberately fail early when required production secrets are missing. A successful local/CI build is not the same as a signed, store-approved public release.

## App identity and launch preparation

The Capacitor application ID is currently `ai.sportspredictor.app`; confirm ownership and availability before first store submission. Tauri bundle identifier is `ai.sportspredictor.desktop`. Both IDs become difficult to change after publication. Confirm product name, legal entity, privacy policy URL, support URL, terms, age rating, data safety/privacy nutrition labels and store screenshots before launch.

## Current scope and honest limitations

This repository adds the shared PWA foundation, Capacitor configuration, Tauri desktop shell configuration, version metadata and release workflow templates. It does not create developer accounts, obtain signing certificates, choose a production domain, provision cloud infrastructure or submit apps to stores. Those require owner-controlled accounts, secrets, legal details and explicit publishing approval.
