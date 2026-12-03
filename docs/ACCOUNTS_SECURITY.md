# Accounts, access control and personal workspace data

## Account API

- `POST /api/v1/auth/register` creates a standard account. Passwords must be 12–128 characters.
- `POST /api/v1/auth/login` creates a 30-day opaque bearer session.
- `GET /api/v1/auth/me` returns the authenticated account and role.
- `POST /api/v1/auth/logout` revokes the current session.
- Send `Authorization: Bearer <access_token>` for account endpoints.

Passwords are stored as salted PBKDF2-HMAC-SHA256 hashes. The server stores only a SHA-256 hash of each random session token. Expired, revoked or disabled-account sessions are rejected. Session tokens are currently held by the web client in browser local storage; protect devices and avoid shared-browser sessions. A future public release should evaluate a same-origin HttpOnly Secure cookie/BFF session design, email verification, recovery flow and stronger edge rate limiting before launch.

## Roles and administrator bootstrap

Registration never accepts a role from the client. New accounts are standard users unless their normalized email appears in the server-side `ADMIN_EMAILS` comma-separated allowlist. Configure this variable before registering the operator account, then remove it from runtime configuration if no further admin bootstrap is needed. Never expose it in frontend variables or commit secrets.

Administrative APIs include provider sync, live/result ingestion, evidence review, research ingestion, background-job inspection/creation, provider diagnostics and `GET /api/v1/admin/users`. These require an administrator bearer session. Standard users can access public match/research read APIs plus their own saved matches and notifications.

## Personal data isolation

Saved matches are unique per user and match. A user can only list, save or remove their own records. System-generated match notifications are visible only to users who saved that match; account-targeted notifications are visible only to their recipient. Read receipts are stored per user so one account marking a shared match alert as read does not mark it read for another account.

Notification preferences support in-app, match, probability, lineup and completion categories. Push preference is deliberately rejected until APNs/FCM delivery and device registration are implemented. No push delivery is claimed in this release.

## Operational rollout

1. Back up the database.
2. Set `ADMIN_EMAILS` to the operator email(s) in the backend environment.
3. Apply migrations with `alembic upgrade head`.
4. Register the operator account and verify `GET /api/v1/auth/me` reports `admin`.
5. Remove temporary bootstrap allowlist values where appropriate and restart the API.
6. Test two standard accounts to verify saved-match, notification and read-receipt isolation.

Email verification, password reset, multi-factor authentication, user account deletion/export, login throttling, admin audit trails and push delivery remain release-hardening work. Do not expose open registration to the public until those controls and a security review are complete.
