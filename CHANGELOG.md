# Changelog

## Chat fixes (2026-12-11; not yet tried by the owner)

- Stop closes the connection to Anthropic at once, also while Claude is still thinking, so it stops
  generating and billing. Before, the connection stayed open until Anthropic sent the next piece.
- A cut-off or declined answer counts as an answer in this month's usage. A cut-off answer is kept as
  context for the next question; a declined one is shown but not sent again.
- A tool chip ("Deadlines", …) appears when the data is actually read, not when Claude starts a read
  that never runs (cut off, or dropped when the request switched models).

## AI-first remake (2026-12-11; not yet tried by the owner)

- The home page is a chat with Claude (Anthropic API, your own key: `jku-hub set-anthropic-key`).
  Claude reads your JKU Hub data through read-only tools and answers; it cannot change anything.
  Answers stream in; Stop, Try again and copy; conversations are kept locally and listed in the
  sidebar. Off until a key is stored; what is sent to Anthropic is listed in the README.
- New layout: a sidebar with the pages, recent chats and the sources panel; a drawer on phones;
  Today moved to `/today` (`g t`), Ask is `/` (`g a`); a calmer palette in light and dark.
- *Settings* → *Assistant*: status, model and this month's usage.
- Removed: the local-AI "Plan my week" (Ollama) and the `JKU_HUB_AI*` settings; ask "Plan my week"
  in the chat instead.
- Database version 5 (conversations and monthly usage), with a backup first.

## Deployment (2026-12-04; not yet deployed)

- Runs on your own server from the `Dockerfile` (Coolify guide: docs/deploy.md). Server mode:
  JKU logins in the background with the stored login (also "Log in to JKU again"), data and Moodle
  files in the `/data` volume, login cookie over HTTPS only, health check built in.
- `jku-hub new-master-key` prints the key for the server's key file. A missing or broken key file
  stops the app at start with a clear message; a data folder that is not a volume is warned about.
- Known: the image was not built on this laptop (Docker Desktop does not start here); the first
  build is the one on the server.

## Milestone 3, part 3: Moodle files (2026-12-04; first download confirmed by the owner)

- Download a course's Moodle files to `~/Uni/<term>/<course>` (`JKU_HUB_FILES_DIR`), one course at a
  time, only after you confirm. Resources and folders only; progress, stop, and a list of what is on
  this computer. Later runs open only what was never downloaded; "fetch all again" gets changed files.
- A copy changed on this computer is never overwritten (`name (2).ext`); names are made safe for
  Windows; nothing can be written outside the course folder.
- Database version 4 (record of downloaded files), with a backup first.
- Known: a folder shown inline on the course page is reported, not fetched; new files inside an
  already downloaded folder arrive only with "fetch all again".

## Milestone 3, part 2 (2026-12-04; not yet tried by the owner)

- Calendar feed: one secret link with classes (recent cancellations marked), registered exams,
  open Moodle deadlines, Zoom meetings and the LVA-Anmeldung periods. Rotate or turn off in *Settings*.
- Push notifications to your own ntfy server: new grades, cancelled or moved classes, exam changes,
  new deadlines and material, reminders 48 h and 6 h before a deadline, exam registration windows,
  LVA-Anmeldung, and "login needed". Without course names or grades unless you switch details on.
  The first run only records what is due, so switching it on does not flood the phone.
- Local AI: "Plan my week" on Today, using a model in your own Ollama. Off by default.
- Settings page.
- Known: "registered" still relies on myJKU's `SIGNON`, so the feed shows only exams with that state.

## Milestone 3 (2026-12-04; new pages confirmed by the owner)

- Database version 3 (local study plan, stored course pages, study times), with a backup first.
- Mensa menus, rooms, study planner, study timer; phone app (installable on the laptop; on a phone only with HTTPS).
- Known: the Mensa source showed no dishes for "JKU Mensa" itself so far (checked on Friday afternoons only).

## Milestone 2 (2026-11-30; timetable confirmed by the owner, grades and exams not yet compared)

- Database version 2 with an automatic backup before the migration.
- myJKU: grades, courses, exams, StEOP, term dates. Studienhandbuch: the own curriculum version.
- Unofficial ECTS-weighted average and curriculum progress.
- Course pages, exams, full news feed, local search, Zoom meetings in the timetable.
- Moodle course content: built, off by default (`JKU_HUB_MOODLE_CONTENT=true`).
- Requests now ask for German, so titles match the curriculum.
- Fixed: a new installation never got the KUSSS and Moodle calendar links, so it had no timetable.
  They are now found automatically, and a login from the app retries the calendars.

**Known limits**
- "Registered" for an exam is read from myJKU's `SIGNON`; that meaning is assumed.
- Moodle announcements are not included; Moodle files are listed only if course content is on.
- "Freie Studienleistungen" lists no courses, so grades there appear as "not matched".
- A plain Moodle calendar entry is probably reported as new when it enters the export's 60-day window (not observed yet).

## Milestone 1 (2026-11-29; its timetable first worked on 2026-11-30, see decisions.md)

**Added**
- Read-only HTTP client: allow-list for every request and redirect, 2 s gap per host, backoff,
  session-expiry detection, redacted raw-response store.
- Login engine (Playwright, persistent profile) with lockout protection: one automatic attempt,
  then a manual login is required.
- KUSSS timetable from the iCal subscription; Moodle calendar export; Moodle courses and timeline.
- SQLite schema, change detection (moved, room changed, cancelled or removed, restored, added),
  sync runner with visible health for every connector, scheduler.
- Local web app: Today, Week, Deadlines, connector status, password protection.

**Known limits**
- The KUSSS feed does not say *why* an event vanished: it is shown as "Cancelled or removed".
- Zoom meetings from Moodle are stored but not shown yet (planned for the timetable).
- Calendar entries that only the Moodle export knows have no type and appear as deadlines.
- Deadlines in the past 14 days and the next 180 days (Moodle export: next ~60 days).
- No database migrations yet; a schema change needs a fresh database.
- The Docker image has not been built or tested.

## Phase 0

Endpoint research, authenticated capture and feasibility report (`docs/`).
