# M2b "Account": password reset by e-mail, sessions, e-mail change

Status: approved by the owner 2026-12-15.

## Why

M2 is closed, but three places in sign-in remain weak (see [handover M2](../handover/m2.md), the "Deferred" section):

1. "Password reset" is a stub: `/restore` always answers 202 and nobody sends an e-mail.
2. Expired sessions are not deleted until they are accessed.
3. The e-mail in the profile changes without a password, and other sessions stay alive.

The owner wants to close this **before** milestone M3 (security), as a separate small milestone M2b. For the portfolio this
shows real work with e-mail and tokens, not a stub. The owner is otherwise happy with sign-in and registration.

## Goals

- A person enters an e-mail on `/restore`, receives an e-mail with a link, sets a new password via the link and immediately lands
  in the app.
- Password reset closes all of that user's previous sessions.
- A user's expired sessions are deleted when they sign in.
- Changing the e-mail requires the current password and closes all other sessions (the current one stays).
- E-mails are actually sent through Resend to the owner's e-mail; locally and in tests they go to Mailpit.

## Non-goals

- A custom domain for e-mail. Owner's decision: the demo is on `*.vercel.app`, and Resend without a domain sends only to the Resend
  account owner's e-mail. That is enough; the owner will explain it to reviewers.
- General request rate limiting, CAPTCHA, security headers: that is M3.
- E-mail confirmation at registration and confirmation of a new e-mail by e-mail.
- Password change from the profile (there is no button in the mockups either).
- HTML e-mail templates: the e-mail is plain text.

## Anti-goals (failure, even if it "works")

- The response or response time of `/password-reset` reveals whether an e-mail is registered.
- The reset token is stored in the database in plain text or works more than once.
- The Resend key ends up in the repository, a log or agent output.
- Tests (pytest or e2e) send a real e-mail over the internet.

## Constraints

- The M2 stack with no new packages: sending uses `smtplib` and `email.message` from the Python standard library.
- Secrets only in `backend/.env` (the owner enters them), and `backend/.env.example` has empty keys.
- Interface and e-mail texts are in English, like the whole app. Every screen is in both themes, with colors from
  `docs/design/README.md`.
- Backend tasks with password reset, sessions and e-mail change are 🔒 (Opus).

## Approaches (the owner's choice is option "a" everywhere)

**Sending e-mail.**
(a) ✅ SMTP from the standard library; the server address comes from settings: Mailpit locally and in tests, Resend SMTP
in real operation. One code path, no packages; we build the message ourselves (~10 lines).
(b) The Resend HTTP API via its package: needs a second path for Mailpit and a new package.

**Reset link.**
(a) ✅ A random token (`secrets.token_urlsafe(32)`), only the sha256 is stored in the database, like sessions. It lives 30 minutes,
works once, and a new request cancels old links.
(b) A signed token with no database record: cannot be revoked and "once" cannot be guaranteed, plus a package.

**Protection from account enumeration and spam.**
(a) ✅ `/password-reset` always answers 202 the same way; the e-mail is sent after the response (a FastAPI background task).
Per e-mail, no more than 1 e-mail per minute and no more than 5 per hour, counted by rows in the database. When exceeded,
the response is the same 202 and no e-mail is sent.

## How it works

### Mail

- New settings (`app/settings.py`), with defaults for Mailpit:
  `smtp_host="localhost"`, `smtp_port=1025`, `smtp_user=""`, `smtp_password=""`, `smtp_starttls=False`,
  `mail_from="Dronex <onboarding@resend.dev>"`, `app_url="http://localhost:3000"`.
  For Resend the owner enters in `backend/.env`: `SMTP_HOST=smtp.resend.com`, `SMTP_PORT=587`,
  `SMTP_USER=resend`, `SMTP_PASSWORD=<API key>`, `SMTP_STARTTLS=true`.
- A module `app/mail.py` with a single function for sending an e-mail (to, subject, text). An SMTP error is written to the log without
  the e-mail content and without the token, and does not reach the client.
- `docker-compose.yml`: a new service `mail` (image `axllent/mailpit`, ports 1025 for SMTP and 8025 for the web inbox).
  For the `api` service, `localhost` in `SMTP_HOST` is replaced with `mail` by the same technique as `DATABASE_URL` with `db`.
- pytest does not send e-mail: sending is replaced in tests and e-mails are collected in a list, regardless of what
  is entered in `backend/.env`.
- The API that Playwright starts also reads `backend/.env`. So `playwright.config.ts` explicitly gives it
  Mailpit: `SMTP_HOST=localhost`, `SMTP_PORT=1025`, empty `SMTP_USER`/`SMTP_PASSWORD`, `SMTP_STARTTLS=false`.
  This way a Resend key in the owner's `.env` does not lead to real e-mails from tests.
- e2e send e-mails to Mailpit (`localhost:1025`) and read them through its HTTP API (`localhost:8025`), picking the e-mail
  by recipient address; each test has its own fresh user, so parallel tests do not interfere.
  Mailpit must be running before e2e: `docker compose up -d db mail` (this does not re-create a running `api`).

### Password reset

- Table `password_resets`: `id`, `user_id` (FK, deleted with the user), `token_hash` (sha256, unique),
  `created_at`, `expires_at` (+30 min), `used_at` (null). An Alembic migration.
- `POST /api/auth/password-reset` `{email}` → always `202`, empty body.
  - User not found → do nothing.
  - Limit exceeded (the last row is younger than 60 s or 5 rows in an hour) → do nothing.
  - Otherwise, a new row and the e-mail in the background: subject "Reset your Dronex password", text with the link
    `{app_url}/restore/new?token=<token>` and the validity "30 minutes".
- `POST /api/auth/password-reset/confirm` `{token, password}`:
  - A token is valid only if it is the user's **newest** row, `used_at` is empty and it has not expired.
    Otherwise → `400` "This link is invalid or expired" (no field).
  - Password: the same rules as at registration (an error → `422`/`400` with the `password` field, as now).
  - Success: a new password hash, `used_at` on all of the user's reset rows, deletion of **all** their sessions, a new session
    (cookie) → `200` with `{email, name}`, like sign-in.
  - Two simultaneous attempts with one token: exactly one succeeds (row lock).

### Sessions

- `start_session` deletes this user's expired sessions before creating a new one.

### E-mail change

- `PATCH /api/me` accepts `current_password`. If `email` is present and differs from the current one:
  - no `current_password` or the password is wrong → `400` with the `current_password` field "Wrong password";
  - success → all of the user's sessions except the current one are deleted.
- Changing only the name does not require a password.

### Screens (design-agent draws, the owner approves)

- `/restore`: unchanged, "Check your e-mail" already exists.
- **New screen `/restore/new`** (on `AuthScreen`, like `/restore`): heading "New password", a password field
  (`PasswordField`, `autoComplete="new-password"`), a "Save" button. Success → `/home` already with a session.
  An invalid or expired link (or no `token`) → a message and a "Request a new link" link to `/restore`.
- **Profile editing**: when the e-mail is changed, a "Current password" field appears; the server error is shown
  below it.

## Tasks (a guide for the plan)

1. Mail: settings, `app/mail.py`, Mailpit in compose, `.env.example`.
2. 🔒 Password reset on the backend: table, two endpoints, limit, e-mail.
3. 🔒 Sessions and e-mail change on the backend.
4. Mockups: `/restore/new` and the "Current password" field (design-agent, both themes).
5. Frontend: the `/restore/new` screen, profile, an e2e of the full path through Mailpit; documents (README: Mailpit and Resend,
   handover M2: remove what is closed, roadmap: an M2b line).

## Left to the implementer's decision

- Names of functions and tests, the structure of `app/mail.py`.
- Whether to delete old `password_resets` rows (for example, older than a day) and when.
- The exact look of the e-mail (within plain text with a link and a validity period).
- Whether to remove the token from the address bar after reading it (`history.replaceState`).
