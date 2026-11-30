# 🌙 nightnotes

**A full-stack notes web app that runs entirely on your own machine.**

nightnotes is a complete full-stack project built with zero external
dependencies: a Python standard-library backend, a SQLite database, and a
vanilla HTML/CSS/JavaScript frontend — all served by one small server.
Register an account, sign in, and keep private notes with search, in a dark
vampire-night themed interface.

## Architecture

```
┌─────────────────────────────────────────────────┐
│  Browser — vanilla HTML / CSS / JS (web/)       │
│  login & register forms · notes grid · search   │
└──────────────────────┬──────────────────────────┘
                       │  JSON over HTTP (Bearer token)
┌──────────────────────▼──────────────────────────┐
│  Backend — Python stdlib http.server            │
│  src/nightnotes/app.py   HTTP routing + static  │
│  src/nightnotes/api.py   REST logic             │
│  src/nightnotes/auth.py  PBKDF2 hashing, tokens │
│  src/nightnotes/db.py    SQLite data layer      │
└──────────────────────┬──────────────────────────┘
                       │
┌──────────────────────▼──────────────────────────┐
│  SQLite database (nightnotes.db)                │
│  users · sessions · notes                       │
└─────────────────────────────────────────────────┘
```

- **Frontend** (`web/`): a responsive single-page UI in plain HTML, CSS and
  JavaScript. No frameworks, no build step — the server serves the files
  directly.
- **Backend** (`src/nightnotes/`): `http.server` handles routing; all API
  logic lives in pure functions that return `(status, payload)`, so the API
  is fully unit-testable without a live server.
- **Database**: SQLite via the standard `sqlite3` module. Passwords are
  stored as salted PBKDF2-HMAC-SHA256 hashes; sessions are opaque random
  tokens with a 7-day expiry.

## Features

- Account registration and sign-in with salted PBKDF2 password hashing
- Login rate limiting — 5 failed attempts per username in 10 minutes locks logins out for 10 minutes (HTTP 429); a successful login resets the counter
- Security headers on every response — strict same-origin CSP, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`
- Token-based sessions (Bearer tokens, 7-day expiry, sign-out revokes)
- Per-user private notes — users can never read or modify each other's notes
- Create, edit, delete and search notes (title + body search)
- Input validation on usernames, passwords, titles and bodies
- Dark vampire-night theme, responsive down to mobile widths
- Zero dependencies — Python 3.10+ standard library only
- Full unittest suite covering auth, storage and API logic

## Run it

```bash
PYTHONPATH=src python3 -m nightnotes
```

Then open <http://127.0.0.1:8000> in your browser.

Options: `--host`, `--port` and `--db` (database file path) are supported,
for example `PYTHONPATH=src python3 -m nightnotes --port 9000`.

## API

All endpoints exchange JSON. Authenticated endpoints expect an
`Authorization: Bearer <token>` header.

| Method | Endpoint            | Description                                  |
|--------|---------------------|----------------------------------------------|
| POST   | `/api/register`     | Create an account, returns a session token   |
| POST   | `/api/login`        | Sign in, returns a session token (429 after 5 failed attempts in 10 minutes) |
| POST   | `/api/logout`       | Revoke the current session token             |
| GET    | `/api/me`           | Current signed-in user                       |
| GET    | `/api/notes`        | List your notes (`?q=` searches title/body)  |
| POST   | `/api/notes`        | Create a note `{title, body}`                |
| GET    | `/api/notes/<id>`   | Fetch one of your notes                      |
| PUT    | `/api/notes/<id>`   | Replace a note's title and body              |
| DELETE | `/api/notes/<id>`   | Delete a note                                |

## Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests
```

The suite covers auth, storage, API logic, login rate limiting (lockout after 5 failures, expiry, reset on success) and the security headers sent by the live server.

## Honest limits

- **Session tokens live in `localStorage`.** The frontend stores the Bearer token in `localStorage`, so any script running on the same origin could read it. The server only serves its own first-party files and sends a strict same-origin CSP, which narrows that risk, but it does not remove it — moving the token to an `HttpOnly` cookie would. That change is not done yet, so do not expose this app on an origin that serves untrusted content.
- **Rate limiting is per-process and in-memory.** It stops online password guessing against one running server; it does not survive a restart and does not help if the app is run behind a shared reverse proxy without per-client keys.
- No password change or account deletion yet.

## Project layout

```
src/nightnotes/   backend package (server, API, auth, database)
web/              frontend (index.html, style.css, app.js)
tests/            unittest suite
```

## License

MIT — see [LICENSE](LICENSE).

Built by [Lavish Gangwar](https://github.com/MrVempiree).
