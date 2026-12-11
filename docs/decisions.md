# Decisions

Running log of product and architecture decisions. Newest at the bottom of each section.

## Owner answers (2026-11-27)

| Question | Answer | Consequence |
|---|---|---|
| Where does it run? | Laptop now, server later | Everything is docker-compose ready from the start; no laptop-only shortcuts. Until a server exists, syncs and notifications only run while the laptop is on. |
| Second factor on JKU SSO? | Password only | Unattended re-login with username + password from the OS keyring. TOTP support stays in the auth engine (stored-secret and manual-headed modes) in case JKU enables it later. |
| Notification channel | ntfy, self-hosted | One ntfy adapter (topic + optional access token from the keyring). No third-party push service. |
| UI language | English, JKU terms in German | English UI; official terms (LVA, VO/UE/KV/PR, Prüfung, Studienplan, StEOP, Notenauskunft) are kept as-is so they match KUSSS. |
| Semester | 3rd–4th (past StEOP) | Exact Studienplan version is read from KUSSS during recon and confirmed with the owner. |
| File downloads | Yes, `~/Uni/<Semester>/<Course>/…` | `%USERPROFILE%\Uni\…` on this laptop; files only, deduplicated by content hash; Opencast stays linked. |
| Priorities | "Do everything" | Full feature list, milestone order unchanged (Phase 0 → M1 → M2 → M3+). Parallel work via subagents where it doesn't touch the same files. |

## Architecture

- **Runtime data lives outside the repo**: `%LOCALAPPDATA%\jku-hub` (Windows) / `~/.local/share/jku-hub` (Linux), overridable with `JKU_HUB_DATA_DIR` for docker volumes. `.gitignore` additionally blocks every secret/session/DB pattern.
- **Secrets**: username/password (and a TOTP secret if ever needed) in the OS keyring (Windows Credential Manager here). Larger secrets (browser storage state, cookies, Moodle WS token, tokenized feed URLs, the PII scrub list) are Fernet-encrypted files under `<data>/secrets`; the Fernet key sits in the keyring. On a keyring-less server the key comes from a file (`JKU_HUB_MASTER_KEY_FILE`, e.g. a docker secret), never an environment variable.
- **Recon captures are redacted before they touch the disk.** `tools/recon/netlog.py` redacts each request as it completes (passwords, cookies, tokens, SAML, device fingerprints); summaries contain shapes and field names, not values. Every JKU username (`k` + 8 digits) and e-mail address is scrubbed generically. Your matriculation number and name (learned from the login form and myJKU `/api2/student`) are kept as encrypted PII terms and scrubbed everywhere. `tools/recon/leakcheck.py` verifies this before anything is read.
- **Python 3.12** venv (`C:\Python312`), pip + `pyproject.toml` (uv isn't installed; can switch later). `selectolax>=1.0` with the lexbor backend (the old Modest backend was removed in 1.0).
- **Repo location**: `%USERPROFILE%\Documents\jku-hub`, its own git repository. `Documents` itself is also a git repo; it sees `jku-hub/` as an embedded repo and never picks up its files.

## Phase 0 outcomes (2026-11-27)

- **Curriculum**: read from myJKU `/api2/student/studies` at runtime; personal study data stays out of the repo.
- **Login**: Shibboleth proxies to NetIQ (`access.jku.at`, `Ecom_User_ID`/`Ecom_Password` after a
  JS device fingerprint). Playwright with a persistent profile is the only login path; cookies
  are exported to `httpx` (verified for KUSSS, myJKU and Moodle).
- **Moodle**: no mobile WS token (service disabled). Session AJAX + tokenized export ICS.
- **Timetable changes**: the KUSSS iCal has no `STATUS`/`SEQUENCE`; detect cancellations and
  moves by diffing snapshots per `UID`.
- **Primary structured source**: myJKU `/api2/*` JSON; KUSSS HTML only as fallback.
- **Browser on this laptop**: bundled headed Chromium fails to start ("Permission denied", cause assumed to be application control); use system
  Chrome/Edge via Playwright `channel`. Bundled Chromium is fine inside Docker.
- **Recon capture**: Playwright's HAR recorder hung on close once (cause not established); replaced by an incremental
  redact-on-write recorder.
- **Mensa**: `menu.jku.at/api/menus` (public JSON, used by myJKU itself) as the primary source.

Open owner decisions: see `docs/feasibility.md` §7.

## Owner decisions on Phase 0 open questions (2026-11-27): defaults accepted

1. **KUSSS HTML** is used as a fallback only (own pages, a few requests per day); myJKU JSON and the iCal feed are primary.
2. **Exam/course registration**: JKU Hub shows a confirmation, then opens the official KUSSS/myJKU page. It never submits registration forms itself.
3. **Password** is stored in Windows Credential Manager for unattended re-login. A failed automatic login is never retried automatically (lockout protection); it raises "re-auth needed".
4. **Frontend**: SvelteKit (static build served by FastAPI), TypeScript strict, Tailwind.

## Two data folders on this laptop (found 2026-11-30)

- Commands run by Claude in the packaged Claude app write to a redirected copy of `%LOCALAPPDATA%`
  (`…\Packages\Claude_…\LocalCache\Local\jku-hub`). The owner's terminal uses the real folder.
  Where both have a file, Claude sees its own copy.
- So the live syncs and the migration rehearsal up to 2026-11-30 ran on Claude's copy. The owner's
  real database had no timetable: the calendar links existed only in Claude's copy, and the setup
  instructions left out `jku-hub discover-feeds`.
- Consequence: what Claude sees in the data folder is not evidence about the owner's installation.
  Open: move the data folder out of `AppData` (owner's decision, it moves live data).

## Local AI only (2026-12-04; replaced on 2026-12-05 by "AI-first", below)

"Plan my week" sends course titles, times and deadlines to a model. It may only be a model the
owner runs: Ollama on this machine by default (`JKU_HUB_AI_ALLOW_REMOTE=true` for the owner's own
server). A cloud AI with the owner's own key was left out on purpose: it would send personal data
to a third party, which ground rule 1 forbids. The answer is shown as plain text, labelled as
possibly wrong; the model gets no tools and cannot change anything.

## Calendar feed without login (2026-12-04)

Calendar apps cannot log in, so `/feed/<secret>.ics` is protected only by a 256-bit secret in the
path (stored encrypted, compared in constant time, never logged: the access log is off). It is off
until created in *Settings*; a new link revokes the old one. Only registered exams are included.

## Moodle files: a button per course (2026-12-04)

Moodle offers no way for this tool to fetch a file without opening its page, and opening it logs
"viewed" (lecturers see it) and can tick view-based completion. The owner chose a button per course
with a confirmation dialog over automatic sync: nothing is opened unless the owner asks for that
course, and the dialog says what Moodle will record. Only the client of a confirmed download may
open resource and folder pages, in exactly the shapes in `docs/endpoints.md` §9. Files go to
`~/Uni/<term>/<course>`; a file changed locally is never overwritten.

## Own server with Coolify (2026-12-04)

The owner deploys one container from the `Dockerfile` on Coolify, on their own server (allowed by
ground rule 1). A server has no keyring, so the Fernet key comes from a file (a Coolify File Mount),
never from an environment variable. There is no window for a login by hand, so "Log in to JKU
again" and `jku-hub login` log in in the background with the stored login: because the owner asked,
an earlier failed automatic attempt does not block it, but it is one attempt and a failure blocks
automatic logins again. Moodle files are saved in the server's volume.

## AI-first: a chat with Claude, the owner's own key (2026-12-05)

The owner asked for an AI-first remake and chose: the chat as the home screen; Claude through
Anthropic's API with the owner's own key (not a local model); read and answer only; a new design,
SvelteKit kept.

This is an exception to ground rule 1 that the owner made knowingly, for the chat only. What goes
to Anthropic: the questions, the conversation so far, and the JKU Hub data the model asks for
through its read-only tools (timetable, deadlines, exams, grades, courses, changes, Mensa, study
plan, study time, rooms, sync status). What never goes there: the JKU username and password, JKU
sessions and cookies, the UI password, the calendar feed link, the ntfy token, downloaded files.
It is off until the owner stores a key (`jku-hub set-anthropic-key`), which is kept like the JKU
login (keyring, or encrypted with the key file on a server) and never in an environment variable.
The page says at the input that questions go to Anthropic. Nothing else in JKU Hub calls Anthropic.

The model's tools call the app's own read endpoints in-process, so it sees exactly what the pages
show, and there is no tool that changes anything. Titles and texts from JKU are data, never
instructions. Answers are rendered as text with a small Markdown subset (no HTML, no images; links
only to JKU sites), and the page's CSP blocks every other origin. Model `claude-opus-5-5` by
default (`JKU_HUB_CHAT_MODEL`), at most 8 tool rounds per question, one question at a time; if
Anthropic's safety check declines a question, the API retries it on its recommended fallback model.
Conversations are stored in the local database and can be deleted there; what was sent is subject
to Anthropic's API terms.

This replaces the Ollama "Plan my week" (section "Local AI only"): "Plan my week" is now a question
in the chat. The `JKU_HUB_AI*` settings are no longer read.

