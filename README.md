# JKU Hub

A personal, local-first dashboard that brings **KUSSS**, **myJKU** and **Moodle** together for one
JKU student. Read-only. Your credentials and data go only to JKU and stay on your machine; the one
exception is the optional chat with Claude, which you switch on with your own Anthropic key.

Status: milestone 3 (timetable, deadlines, grades, exams, planner, Mensa, rooms, timer, calendar
feed, notifications, Moodle file downloads per course) and the AI-first remake: a chat with Claude as the home page. See [CHANGELOG.md](CHANGELOG.md),
[docs/feasibility.md](docs/feasibility.md) and [docs/endpoints.md](docs/endpoints.md).

## Setup (Windows)

Requirements: Python 3.12, Node 22+, Git, Google Chrome or Microsoft Edge.

```powershell
py -3.12 -m venv .venv
```
```powershell
.venv\Scripts\python.exe -m pip install -e ".[dev]"
```
```powershell
npm --prefix frontend ci
```
```powershell
npm --prefix frontend run build
```

First run (you are asked for the passwords in the terminal; they are never shown or logged):

| Command | What it does |
|---|---|
| `.venv\Scripts\jku-hub.exe set-ui-password` | password for the local web page |
| `.venv\Scripts\jku-hub.exe login` | opens a browser window; you log in to JKU yourself |
| `.venv\Scripts\jku-hub.exe serve` | runs JKU Hub at <http://127.0.0.1:8321> |
| `.venv\Scripts\jku-hub.exe set-credentials` | optional: JKU login in Windows Credential Manager, for automatic re-login |

The calendar links are found automatically after the login. If KUSSS has no calendar link yet,
the app says so: create one once in KUSSS under *Terminexport*. JKU Hub never
creates, changes or deletes anything at JKU.

Other commands: `sync [name]`, `sync <name> --accept-removals`, `login --unattended`,
`forget-credentials`, `new-master-key` (for a server, see below).

## Optional features (all off until you switch them on)

Settings go into environment variables or a `.env` file next to `pyproject.toml` (never secrets).
The *Settings* page in the app shows what is on.

| Feature | How to switch it on |
|---|---|
| Calendar feed for your calendar app | *Settings* → *Calendar feed* → create a link. Anyone with the link can read the calendar; a new link revokes the old one. Phones can use it only once they can reach this computer or your server. |
| Push notifications (ntfy) | `JKU_HUB_NTFY_URL=https://<your ntfy server>/<long random topic>`, optional `jku-hub set-ntfy-token`. Messages carry no course names or grades unless `JKU_HUB_NTFY_DETAILS=true`. The public `ntfy.sh` is refused unless `JKU_HUB_NTFY_ALLOW_PUBLIC=true`. Rules: [docs/notifications.md](docs/notifications.md). |
| Chat with Claude (the home page) | `jku-hub set-anthropic-key` (asks for your Anthropic API key, checks it, stores it like the JKU login; `jku-hub delete-anthropic-key` removes it). Model: `JKU_HUB_CHAT_MODEL` (default `claude-opus-5-5`), effort: `JKU_HUB_CHAT_EFFORT` (default `medium`). **What goes to Anthropic:** your questions, the conversation so far, and the JKU Hub data Claude reads through its read-only tools (timetable, deadlines, exams, grades, courses, changes, Mensa, study plan, study time, rooms, sync status). **Never:** your JKU login, JKU sessions, the UI password, the feed link, the ntfy token or files. Claude can only read; it changes nothing. Conversations are kept in the local database; delete them from the sidebar. Costs are billed to your Anthropic account; *Settings* → *Assistant* shows this month's usage. Details: [docs/decisions.md](docs/decisions.md#ai-first-a-chat-with-claude-the-owners-own-key-2026-12-05). |
| Moodle course content | `JKU_HUB_MOODLE_CONTENT=true`. It probably updates "last access to course", which lecturers can see. |
| Moodle files on this computer | Always there, never automatic: on a course's page, *Files* → *Download files from Moodle…*, then confirm. Each opened file and folder counts as **viewed** in Moodle (lecturers can see it). Files go to `~/Uni/<term>/<course>`; choose another folder with `JKU_HUB_FILES_DIR`. A copy you changed is never overwritten. Details: [docs/api.md](docs/api.md#moodle-file-downloads-per-course-only-on-request). |

## Safety

- Every request must match an allow-list (`backend/core/policy.py`); everything else is refused,
  including redirects. The password is typed only into `https://access.jku.at`.
- One automatic login attempt. If it fails, automatic login stays off until you log in by hand.
- Secrets: OS keyring, or encrypted files whose key is in the keyring (on a server: in a key
  file, never in an environment variable). Data:
  `%LOCALAPPDATA%\jku-hub` (Linux: `~/.local/share/jku-hub`), never in the repository. The database
  itself is **not** encrypted; use disk encryption if others can access this machine.
- Offline reading: while you are logged in, the browser keeps recent answers (grades included) in
  its cache on this machine, unencrypted. They are deleted when you log out or the session ends.

## Deploy on your own server

One container from the `Dockerfile`, e.g. on [Coolify](https://coolify.io): see
[docs/deploy.md](docs/deploy.md). On a server, logins to JKU run in the background with your stored
JKU login, and the phone app and calendar feed work over HTTPS.

## Development

```powershell
.venv\Scripts\python.exe -m pytest -q
```
```powershell
.venv\Scripts\python.exe -m ruff check .
```
```powershell
.venv\Scripts\python.exe -m mypy
```

Frontend: `npm run check`, `lint`, `test`, `build` in `frontend/`.

```text
backend/core/         policy, HTTP client, secrets, database, change detection, rooms
backend/auth/         JKU login (Playwright), session store, lockout protection
backend/connectors/   kusss, moodle, myjku, curriculum, mensa
backend/notify/       notification rules and the ntfy sender
backend/ai/           chat with Claude: key, read-only tools, storage, streaming loop
backend/sync/         sync runner        backend/api/  HTTP API        backend/cli.py
frontend/             SvelteKit app
tools/recon/          Phase 0 capture and probes
docs/                 endpoints, feasibility, decisions, API contract, research
```
