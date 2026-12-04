# Phase 0 feasibility report

Date: 2026-11-27. Based on desk research (three reports in `research/`), public probes and one
authenticated capture of the owner's own account (redacted; see `endpoints.md`).

**Verdict: everything in the brief is feasible.** No feature is blocked. One login step must run
in a real browser (NetIQ device fingerprinting); after that, all data comes over plain HTTP. Three
assumptions in the brief turned out wrong and change the design (§2).

---

## 1. Feature matrix

Reliability: **High** = official feed or stable JSON API with a fallback · **Medium** = internal
API/HTML that may change, with tests and a fallback · **Low** = brittle or partly manual.

### MVP (milestones 1–2)

| Feature | Primary source | Access | Fallback | Reliability | Blockers / notes |
|---|---|---|---|---|---|
| Today: next class, today's schedule | KUSSS iCal (K1) | token URL, no session | myJKU `kusss/calendar` (M1, has `room`) | High | none |
| Today: deadlines in 72 h | Moodle `core_calendar_get_action_events_by_timesort` (D3) | session AJAX | Moodle export ICS (D4, token), myJKU `moodle/calendar` (M2) | High | Moodle session lasts 4 h → re-login handled by the auth engine |
| Today: "new since last visit" | own diff store | – | – | High | needs the diff engine (M2) |
| Week timetable + cancellations/room changes | KUSSS iCal snapshots, **diffed per UID** | token | myJKU M1 as a second source | Medium-High | **no `STATUS`/`SEQUENCE` in the feed**: "cancelled" = UID disappeared, so a first sync can't show past cancellations |
| Deadlines inbox (done/hidden locally) | Moodle AJAX action events | session | export ICS | High | `CATEGORIES` in the ICS links deadlines to LVA numbers |
| Course pages (KUSSS info + Moodle content) | myJKU `assignment/{term}` (M5/M6) + Moodle `core_courseformat_get_state` | session JSON + AJAX | KUSSS `listmystudentlvas` (K5) | High (info) / Medium (Moodle content) | corrected 2026-11-29: Moodle notifications are empty for this account and no list function is available over AJAX as far as known, so announcements need opening forum pages (logged as viewed): owner's decision |
| What's-new feed | diff of all connectors | – | – | High | own logic, fixture-tested |
| Grades + ECTS-weighted average | myJKU `student/certificates` (M8): `grade.gpaValue`, `gpaRelevant`, `ects` | session JSON | KUSSS `gradeinfo` (K4) | High | "mit Erfolg teilgenommen" etc. are non-numeric and `gpaRelevant=false`, so they're excluded from the average |
| ECTS vs curriculum | M4 `ectsSum`, M14 StEOP, M13 Studienplan version + Studienhandbuch `/curr/{n}` | JSON + public HTML | – | Medium | curriculum structure must be parsed from Studienhandbuch HTML once per version |
| Unified search | local SQLite FTS5 | – | – | High | PDF text extraction later |

### Milestone 3+

| Feature | Source | Access | Reliability | Notes |
|---|---|---|---|---|
| Notifications via ntfy | own diff events | – | High | only while the machine is on, until it moves to a server |
| Deadline reminders T-48h / T-6h | deadlines table | – | High | |
| Exam registration windows | myJKU `exam/course` (M10: `examRegistrationBegin/End`, `examUnregistrationDeadline`) + `availableTerms` (M12: `mainRegistrationPeriod`, `coursesPeriod`…) | session JSON | High | |
| Session-expired alert | auth engine | – | High | "tap to re-auth" opens a headed login |
| File sync to `~/Uni/<Semester>/<Course>` | `core_courseformat_get_state` lists files, but only with their activity page, **not** the direct `pluginfile.php` address | session | **Open** | corrected 2026-11-29: downloading without opening activity pages is unsolved |
| Opencast download (ffmpeg) | `media.jku.at`/`stream.jku.at` | session (LTI) | Low-Medium | owner chose "files only"; Moodle ToU 4.4.1 forbids passing recordings on |
| Merged ICS at a secret URL | own server | – | High | served locally; phone access only once on a server or VPN |
| Exam center | M10, M11, KUSSS K7 | session | High | registration itself: link out to KUSSS/myJKU (see §4) |
| Curriculum planner + prerequisites | Studienhandbuch (public) + M8/M14 | HTML + JSON | Medium | prerequisites are free text in the Studienhandbuch, so some manual curation is needed |
| Mensa widget | `menu.jku.at/api/menus` (public JSON, used by myJKU itself) | none | High | fallback `backend.mensen.at` GraphQL, KHG/Raab HTML |
| Room finder | hand-curated prefix table → building page/PDF | – | Medium | no per-room URLs exist |
| Pomodoro, time log, PWA, dark mode | local | – | High | |
| Optional AI layer | local model or BYO key, off by default | – | High | never required |

---

## 2. Brief assumptions that changed

| Brief said | Reality (verified) | Design change |
|---|---|---|
| Moodle Web Services token via the mobile-app SSO launch (rung 1) | `enablemobilewebservice=0`; `launch.php` → 404 `servicenotavailable` | Moodle uses **session AJAX** (rung 2) + **export ICS** (rung 3). Both verified from `httpx`. |
| Cancellations via `STATUS:CANCELLED` + `SEQUENCE` | The KUSSS feed has neither property | **UID-based snapshot diffing**; myJKU messages can back up date and room changes, but showed no cancellations |
| Plain-HTTP Shibboleth login may work (Studo+-style) | Shibboleth now proxies to **NetIQ** (`access.jku.at`) with a JS device fingerprint; no ECP | **Playwright is the only login path**, with a persistent profile. Cookies are then exported to `httpx` (verified for all three systems). |
| myJKU "if a clean JSON API exists, prefer it" | It does: `/api2/*` covers timetable, courses, grades, exams, registration windows, StEOP, notifications | **myJKU is the primary structured source**; KUSSS HTML is the fallback |
| Moodle at `/jku` (pymoodle) | wwwroot is `https://moodle.jku.at` | config default fixed |

Other environment findings:

- **This laptop blocks Playwright's bundled (unsigned) Chromium** ("Permission denied", likely
  Windows application control). The auth engine uses the signed system Chrome/Edge
  (`channel="chrome"`/`"msedge"`) natively, and bundled Chromium inside Docker (Linux).
- Playwright's built-in HAR recorder hung on close once (cause not established). The recon tool
  now uses its own incremental, redact-on-write recorder (`tools/recon/netlog.py`, tested).

## 3. Auth engine design (milestone 1)

1. **Login**: Playwright, persistent profile in `<data>/browser-profile` (stable NetIQ device
   fingerprint). Fills `Ecom_User_ID`/`Ecom_Password` from the OS keyring, or runs headed for a
   manual login. A second-factor page, if it ever appears, is never automated: JKU Hub sends
   "re-auth needed" and offers a headed login.
2. **Silent SSO**: one IdP session logs in all three SPs (verified). Visit each SP's protected
   page once to mint its cookie.
3. **Export**: `storage_state` → per-host `httpx` cookie jars, stored Fernet-encrypted.
4. **Expiry detection**: redirect to `shibboleth.im.jku.at` (any system); non-JSON body (myJKU);
   missing logout link on `/my/` (Moodle, because of guest access). Then re-login, with backoff.
5. **Lifetimes**: Moodle 4 h; KUSSS, myJKU and the IdP still valid after ~45 min. `ConnectorState` records
   real expiry times so the intervals can be tuned.

## 4. Safety: read-only enforcement

- The HTTP client has a **hard deny-list** (see `NEVER` rows in `endpoints.md`), enforced below
  the connectors: exam/course (de)registration, `disenroll-study.action`, calendar-link
  create/delete, `PUT /api2/messages/read`, settings writes, Moodle write functions, logout.
- Allowed non-GET calls are an explicit allow-list: Moodle AJAX read functions, the Moodle export
  form, the KUSSS exam search form, myJKU `exam/subject/curricula/my`.
- **Recommendation**: state-changing features (exam registration) open the official page
  (KUSSS/myJKU) in the browser after a confirmation dialog, instead of JKU Hub submitting forms.
  That stays within "explicit confirmation" and avoids re-implementing KUSSS's registration
  rules. The decision is yours.

## 5. Load and sync plan

| Job | Interval (+ jitter ±10 %) | Requests per run |
|---|---|---|
| KUSSS iCal | 6 h + on demand | 1 |
| Moodle export ICS | 30 min | 1 |
| Moodle AJAX (courses, action events, notifications) | 30 min | 3–4 |
| Moodle course state (per course) | 6 h, staggered | ~10 |
| myJKU calendar + messages/count | 30 min | 2 |
| myJKU grades/exams/terms | 2 h | 3–4 |
| Mensa | daily 09:00 | 1–3 |

That's roughly 15 requests per 30 minutes across three hosts, far below what the myJKU web app
itself generates (it polled `messages/count` 51 times in one session). The client has a per-host
minimum gap of 2 s, exponential backoff on 4xx/5xx/timeouts, a pause in Moodle's February/August
upgrade windows, and ETag/Last-Modified caching where offered. Raw responses are kept for debugging
with rotation (last 20 per endpoint).

## 6. IT rules and policy

Sources: Moodle terms of use (Aug 2022), the ZID Betriebs- und Benützungsordnung (1999, in force),
the JKU privacy notice, and `robots.txt` files (details in `research/public-probes.md` §1).

- **No published JKU rule forbids** a personal, read-only, single-user tool that uses your own
  login. **None explicitly allows it either.**
- Binding constraints, all designed in: your own credentials only, never shared; use for your
  studies; no load that disrupts operation; no redistribution of course materials or other
  people's data; no service for third parties.
- **KUSSS `robots.txt` disallows `/kusss/`.** That file addresses crawlers. JKU Hub fetches only
  your own pages, logged in, a few times a day, and prefers the official iCal feed, which is
  arguably within its spirit. **This is your call**: the alternative is to drop KUSSS HTML
  entirely, which works because myJKU covers the same data.
- Moodle logs every access and lecturers see activity reports. JKU Hub never opens activity pages
  automatically, so it can't inflate "viewed" counts or tick completion.
- Never auto-accept site policies or consent screens.
- Optional courtesy: a short note to the IT service desk describing the tool.

## 7. Decisions for the owner

1. KUSSS HTML (robots.txt): use it as a fallback, or myJKU + iCal only?
2. Exam/course registration: link-out after confirmation (recommended), or in-app submit after confirmation?
3. Store the JKU password in Windows Credential Manager for unattended re-login (your earlier
   answer), or keep only sessions and re-login by hand? The design supports both.
4. Frontend: **SvelteKit** recommended over Next.js. It's a smaller runtime for a dense
   dashboard, has first-class PWA support (`vite-plugin-pwa`) and shadcn-svelte offers the same
   component style, and nothing here needs React's server components.
