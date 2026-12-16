# Handover: milestone M2b (account)

State as of 2026-12-15, `main` = `c9dfe80`. Spec: [`docs/spec/2026-12-15-m2b-account-design.md`](../spec/2026-12-15-m2b-account-design.md),
plan: [`docs/plans/2026-12-15-m2b-account.md`](../plans/2026-12-15-m2b-account.md), mockups: [`docs/design/m2b-account/`](../design/m2b-account/),
previous milestone: [`m2.md`](m2.md).

Why: to close three weak spots of sign-in from M2 before the M3 security milestone: the password reset stub, piling-up sessions and e-mail
change without a password.

## 1. What was done (tasks #85–#89)

| Task | PR | Result |
|---|---|---|
| #85 M2b.1 | #91 | Sending e-mail over SMTP (`app/mail.py`), Mailpit in `docker compose`, the settings `SMTP_*`, `MAIL_FROM`, `APP_URL` |
| #86 M2b.2 🔒 | #92 | Password reset: the `password_resets` table (migration `0002`), `POST /api/auth/password-reset` and `/confirm`, an e-mail limit |
| #87 M2b.3 🔒 | #93 | Sign-in deletes the user's expired sessions; e-mail change only with the current password, other sessions are closed |
| #88 M2b.4 | #90 | Mockups "New password", "invalid link", the "Current password" field (approved by the owner as is) |
| #89 M2b.5 | #94 | The `/restore/new` screen, the profile field, e2e of the full path through Mailpit, documentation |

Result: pytest 110, e2e 186, all green.

## 2. How it works

**E-mail.** `app.mail.send(to, subject, text)` is synchronous, `smtplib` + `EmailMessage`, a 10 s timeout. An SMTP error is not
raised: only `mail to <domain> failed: <type>` goes to the log. The server address comes from the settings: Mailpit by default
(`localhost:1025`), Resend in real use. No new packages.

**Password reset** (`app/routers/password_reset.py`):
1. `POST /api/auth/password-reset {email}` → always `202` with an empty body. All the work (user lookup, limit, write,
   e-mail) runs in the background after the response, so the response time does not reveal whether an account exists.
2. Background: its own DB session, the user is locked with `FOR NO KEY UPDATE` (the limit race is closed, sign-in and orders do not wait),
   the limit is no more than 1 e-mail per 60 s and no more than 5 per hour. The lock is released before the e-mail is sent.
3. The token is `secrets.token_urlsafe(32)`, and only its sha256 is in the database. The e-mail: subject `Reset your Dronex password`, link
   `{APP_URL}/restore/new?token=…`, valid for 30 minutes. *(Since M3 it is `/restore/new#token=…`, see [`m3.md`](m3.md).)*
4. `POST /api/auth/password-reset/confirm {token, password}` → only the user's newest unused link works
   (the row is locked, in a race of two confirmations there is one 200). On success: a new password, all links consumed,
   all sessions deleted, a new session → `200 {email, name}`. Otherwise `400 This link is invalid or expired`. A short password
   → `422` on `password`, and the link stays usable.

**Sessions.** `start_session` deletes this user's expired sessions. `app.auth.drop_sessions(db, user_id, keep=None)`
deletes the user's sessions except the one from the `keep` cookie; it does not commit.

**E-mail change.** `PATCH /api/me` accepts `currentPassword`. If the normalized e-mail is different: the password is checked
before whether the address is taken (`400 Wrong password` on `currentPassword`, nothing is saved), and on success all
sessions except the current one are closed. The same address in a different case or with spaces is not a change.

**Frontend.**
- `/restore/new` (`src/app/restore/new/page.tsx`): the token is read from the address and removed at once (`history.replaceState`);
  the path has `Referrer-Policy: no-referrer` in `next.config.js` *(since M3 in `src/proxy.ts`)*. No token or a 400 response gives
  the "This link is invalid or expired" screen with the caption "Password recovery links work once and for 30 minutes." and the link
  "Request a new link".
- Profile: the "Current password" field appears only when the e-mail is changed; the error is under the field.
- Client: `confirmPasswordReset(token, password)`, `updateMe({ name?, email?, currentPassword? })`.
- `PasswordField` accepts `placeholder`.

## 3. How to run

```bash
docker compose up -d                 # db + api + mail (Mailpit); after changing compose: docker compose up -d api
npm run dev                          # http://localhost:3000
```

Locally, e-mails are in the Mailpit inbox: http://localhost:8025.

**Real e-mail via Resend.** Without its own domain, Resend sends only to the e-mail of the Resend account owner, which is enough
for the demo (owner's decision). In `backend/.env` (names are in `backend/.env.example`): `SMTP_HOST=smtp.resend.com`,
`SMTP_PORT=587`, `SMTP_USER=resend`, `SMTP_PASSWORD=<Resend API key>`, `SMTP_STARTTLS=true`; then `docker compose up -d api`.
For the Vercel demo, `APP_URL` with the site address.

## 4. How to check

```bash
docker compose up -d db mail
cd backend && uv run pytest          # e-mails are replaced by the outbox fixture, nothing goes to the network
npm run lint && npm run build && npm run test:e2e   # e2e read e-mails from Mailpit (readMail in tests/helpers.ts)
```

The API that Playwright starts always sends to Mailpit: `playwright.config.ts` sets its `SMTP_*` and `APP_URL`, so the
Resend key from `backend/.env` does not get into the tests.

**Live API checks by agents** go only the same way as Playwright, and the database address is not printed:
`tests/e2e/e2e_db.py setup`, then `DATABASE_URL="$(… e2e_db.py url)" uvicorn … --no-proxy-headers` (mandatory since M3:
otherwise uvicorn takes the IP from `X-Forwarded-For` and the attempt limits can be bypassed), and finally `e2e_db.py drop`.
Test addresses are `@example.org`.

## 5. Lessons of the milestone

- No `git commit -a` in the main copy: the owner sometimes has local edits of their own (that is how an edit to
  `.claude/settings.json` got into main; the owner kept it: `gh pr merge` now runs without confirmation).
- Agents do not recreate the owner's containers: the coordinator started Mailpit, and the owner recreates `api`.
- Call e-mail sending in code through the module (`mail.send`), otherwise the substitution in tests does not work.
- The end-to-end `journey` failed three times under load and passed on retry; it will be investigated separately before M3.

## 6. Deferred (M3 and later)

What was closed in M3 is in [`m3.md`](m3.md).

- ~~Password guessing on sign-in and in `PATCH /api/me` is not limited~~: closed in M3 (#99, attempt limits).
- ~~The reset token stays in the Next request log when the link is first opened~~: closed in M3 (#101, `#token=`).
- ~~Old `password_resets` rows are not deleted~~: closed in M3 (#103, `app/cleanup.py`).
- ~~The screenshot of the empty "New password" form in e2e is taken after an error~~: fixed in M3 (PR #109).
- E-mail confirmation at registration and of a new e-mail, password change from the profile: not done.
- The rest of the deferred items from M2 are in [`m2.md`](m2.md), section 6.
