# Account security hardening

This increment hardens the existing local account foundation. It is not a declaration that public account security is complete.

## Implemented

- Browser sign-in and registration issue a 30-day opaque session in an HttpOnly cookie. The raw token is never returned in the JSON response and is not stored in browser localStorage.
- Session token hashes remain in the database; logout revokes the current session.
- Bearer authentication remains available for non-browser clients during the transition. Native clients should use an OS-protected credential store rather than browser localStorage.
- Cookie-authenticated unsafe requests require an Origin matching CORS_ALLOWED_ORIGINS. CORS credential support is enabled only for the explicit configured origin list.
- Sign-in attempts are counted by SHA-256 fingerprints of normalized email and client IP. Eight failed attempts within a 15-minute window trigger a 15-minute lock. Raw IP/email values are not stored in the throttle table.
- Security audit events record registration, successful/failed login, disabled-account login and logout. Email/IP values are represented by one-way SHA-256 fingerprints.
- Authenticated users can export account/workspace data as JSON and permanently delete their account after password confirmation. User-owned sessions, saved matches, preferences, read receipts and notifications are removed explicitly.

## Local configuration

The Docker Compose local profile uses:
- AUTH_COOKIE_SECURE=false
- AUTH_COOKIE_SAMESITE=lax
- CORS_ALLOWED_ORIGINS=http://localhost:3000,http://127.0.0.1:3000,http://localhost:3001,http://localhost:3011

For HTTPS deployments, set AUTH_COOKIE_SECURE=true. Keep SameSite=Lax for same-site deployments. If a cross-site frontend/backend arrangement requires SameSite=None, HTTPS and Secure cookies are mandatory. Configure only exact trusted frontend origins; never use wildcard origins with credentials.

The API container receives ADMIN_EMAILS as a server-side environment variable. Do not put the allowlist in frontend code.

## Still required before public registration

- Email verification and secure password-reset flows, backed by a configured transactional email provider and expiring, single-use tokens.
- MFA/TOTP with encrypted secret storage, recovery codes and step-up checks for sensitive actions.
- Distributed rate limiting for multi-instance deployments, plus trusted-proxy configuration before using forwarded client IP headers.
- Session inventory/revocation UI, suspicious-login detection and session rotation policy.
- CSRF integration tests against the deployed origin topology, secure-cookie tests and full browser/mobile device testing.
- Independent security review and penetration testing.

Do not enable public registration until the outstanding controls and operational secrets are configured and verified.
