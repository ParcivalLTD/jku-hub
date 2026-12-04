# JKU endpoints

Verified map of every JKU endpoint JKU Hub uses or considered. Nothing gets built on an
endpoint until its status here is `VERIFIED-*`. Last full verification: **2026-11-27**.

| Status | Meaning |
|---|---|
| `VERIFIED-AUTH` | Seen in the owner's authenticated capture `20261127-144305` (redacted HAR) or a follow-up probe |
| `VERIFIED-LIVE` | Seen in a live public response (no login) |
| `FROM-CODE` | Prior-art source only (see `research/prior-art.md`) |
| `TODO` | Needed later, not yet verified |
| `VERIFIED-SOURCE` | Read in Moodle's own source code for the version JKU runs; not yet seen live |
| `REJECTED` | Verified not to work, or deliberately not used |
| `NEVER` | State-changing: on the HTTP client's hard deny-list |

Conventions: `<redacted>` secret, `<pii>` personal, `{n}` numeric id, `str`/`int`/`datetime`/`url`
value types. Examples are **shapes**, never real data. Raw evidence lives outside the repo in
`%LOCALAPPDATA%\jku-hub\recon\` (redacted HAR, `summary.md`, `feeds-probe.md`). Background:
[prior-art](research/prior-art.md) · [public probes](research/public-probes.md) ·
[myJKU static](research/myjku-static.md).

---

## 1. Login (SSO)

```text
Browser → https://<sp>/<protected>                       302 → Shibboleth IdP (SAML2 Redirect)
  shibboleth.im.jku.at/idp/profile/SAML2/Redirect/SSO     200 "Loading Session Information" (JS auto-POST)
  … /idp/profile/Authn/SAML2/POST/SSO/start               302 → access.jku.at  (Shibboleth proxies to NetIQ)
  access.jku.at/nidp/saml2/sso                            200 device-recon form, JS auto-POST:
        option, deviceAttributes, fingerprint, deviceFetchGuidance, innerCall, rid, firstTimeFingerprint
  access.jku.at/nidp/saml2/sso (POST)                     200 "JKU Login Service", heading "Login to <SP>":
        option, Ecom_User_ID (text), Ecom_Password (password)          ← the only human step
  access.jku.at … (POST ×3)                               SAMLResponse back to Shibboleth
  shibboleth …/Authn/SAML2/POST/SSO (POST)                302 → localStorage write page (JS auto-POST)
  https://<sp>/Shibboleth.sso/SAML2/POST                  302 → original URL; SP session cookie set
```

| Fact | Value | Status |
|---|---|---|
| IdP | `https://shibboleth.im.jku.at/idp/shibboleth`, delegating authentication to **NetIQ Access Manager** at `access.jku.at` | `VERIFIED-AUTH` |
| Credentials form | `Ecom_User_ID` / `Ecom_Password`, after a **JavaScript device-fingerprint** step | `VERIFIED-AUTH` |
| Second factor | None shown for this account | `VERIFIED-AUTH` |
| Silent SSO | After one login, KUSSS and myJKU logged in **without any form** (IdP session reused) | `VERIFIED-AUTH` |
| SPs | KUSSS `https://www.kusss.jku.at/shibboleth`, myJKU `https://my.jku.at/shibboleth-sp`, Moodle `https://moodle.jku.at/shibboleth`; ACS `https://<host>/Shibboleth.sso/SAML2/POST` | `VERIFIED-LIVE` |
| Non-browser login | No ECP endpoint; NetIQ requires JS fingerprinting; IdP and Moodle forbid framing | `VERIFIED-LIVE` → `REJECTED` |
| Cookie export | Browser cookies (Playwright `storage_state`) work in a plain `httpx.Client` for all three systems ~45 min after login | `VERIFIED-AUTH` (`session_probe`) |

**Consequence**: login runs in Playwright with a **persistent profile** (stable device
fingerprint, so NetIQ risk checks see a known device). Cookies are exported to `httpx` for every
data request. Session expiry is detected as "redirect to `shibboleth.im.jku.at`" (all systems),
"non-JSON response" (myJKU) or "no logout link on `/my/`" (Moodle).

---

## 2. myJKU (`https://my.jku.at`): primary structured source

Same-origin JSON under `/api2/`, authenticated by the Shibboleth SP cookie only (no bearer
token, no CSRF header on reads). Everything, including the SPA shell, is behind login
(`VERIFIED-LIVE` 302). An expired session returns **302 to the IdP, not 401**.

| # | Method + path | Purpose | Response shape (abridged) | Status |
|---|---|---|---|---|
| M1 | `GET /api2/calendar/cockpit/kusss/calendar?dateTypes=COURSEDATE,ASSIGN,CHECKMARK,QUIZ,EXAMREGISTRATION,TERMDATE,EVALUATION&fromDate=YYYY-MM-DD&toDate=YYYY-MM-DD` | **My Week / timetable** | `[{id, courseClassVariantTitle, begin, end, room, courseNr, termId, groupType, courseType:"UE"\|"VO"…, moodleUrl, eventType, termDateType, evaluationData:[], externalUrl}]` | `VERIFIED-AUTH` |
| M2 | `GET /api2/calendar/cockpit/moodle/calendar?dateTypes=…&fromDate&toDate` | Moodle deadlines (as myJKU sees them) | same item shape, `eventType:"ONEDAY"`, `moodleUrl` | `VERIFIED-AUTH` |
| M3 | `GET /api2/calendar/cockpit/{kusss,moodle}/calendar/dateIndicator?fromDate&toDate` | Days with entries | `{dateIndicators:{"YYYY-MM-DD":bool}}` | `VERIFIED-AUTH` |
| M4 | `GET /api2/calendar/cockpit/termInfo` | Current term + ECTS sum | `{assignmentCount, ectsSum, termId, termBegin, termEnd, termCoursesBegin, termCoursesEnd}` | `VERIFIED-AUTH` |
| M5 | `GET /api2/assignment/{term}` (e.g. `2026W`) | **My courses** | `[{studentAssignmentCourse:{course:{courseClass:{courseClassId, courseClassType, shortName, name, ects, hoursPerWeek}, courseClassVariant:{shortForm, title}, courseNr, headTeachers:[{firstName,lastName}], subtitle, termId}}, moodleUrl, unregisterDeadline, studienhandbuchUrl, mandatorySteopCourse, evalStatus}]` | `VERIFIED-AUTH` |
| M6 | `GET /api2/assignment/{term}/{n}/courseDates/{n}` | Course detail + dates | `{studentAssignmentCourse…, moodleUrl, messages:[], schedule:[{groupType, courseDateId, …, headTeachers}]}` | `VERIFIED-AUTH` |
| M7 | `GET /api2/assignment/issuesIndicators?termId=2026W` | Per-course warning flags | `[{issuesIndicator, courseNr}]` | `VERIFIED-AUTH` |
| M8 | `GET /api2/student/certificates` | **Grades**, grouped by term | `{certificates:{"2026S":[{type:"COURSE_CERTIFICATE", examDate, ects, hoursPerWeek, grade:{shortForm, description, positive, numeric, gpaRelevant, gpaValue}, curriculumId, steopInterim, course:{…}}]}}` | `VERIFIED-AUTH` |
| M9 | `GET /api2/eprint/selectiveStudySuccess/grades?studyNumber=…` | Grades per study (flat) | `{certificates:[…same item…]}` | `VERIFIED-AUTH` |
| M10 | `GET /api2/exam/course?selected=ASSIGNMENTS` | **Exams** for my courses | `[{examId, courseNr, courseType, examDateBegin, examDateEnd, examMode, location, examRegistrationState, examRegistrationPeriod:{examRegistrationBegin, examRegistrationEnd, examUnregistrationDeadline, activeRegsCount, maxRegistrations, outOfPeriodIndicator}, pastExamIndicator, issuesIndicator}]` | `VERIFIED-AUTH` |
| M11 | `GET /api2/exam/subject/registrations/current`, `POST /api2/exam/subject/curricula/my` (body `{}`, a query) | Subject exams | `[]` for this account | `VERIFIED-AUTH` |
| M12 | `GET /api2/student/availableTerms`, `/api2/student/inscribedTerms` | **Registration windows** per term | `[{termId, semesterPeriod, coursesPeriod, coursesAllocationPeriod, mainRegistrationPeriod, admissionsPeriod, normalPaymentPeriod, …:{startDate,endDate}}]` | `VERIFIED-AUTH` |
| M13 | `GET /api2/student/studies` | Study program + **Studienplan version** | `[{studyDesc:{shortDesc, typeDesc, inscriptionState, steopCompleted, studyBegin, studyId}, studyPartOptions:[{studyPartDesc:{studyPartTitle, studyPartTerm, steopTerm}, curriculumId}]}]` | `VERIFIED-AUTH` |
| M14 | `GET /api2/student/steop/{curriculumId}` | StEOP progress | `{steopState, steops:[{steopVersion, steopGroups:[{courseClasses:[…], requiredEcts, completedEcts}]}]}` | `VERIFIED-AUTH` |
| M15 | `GET /api2/student` | Profile (PII) | `{firstName, lastName, studentId, userName, birthDate, addresses…}` | `VERIFIED-AUTH`, **not stored** beyond the display name |
| M16 | `GET /api2/messages?page=0&size=20`, `GET /api2/messages/count` | Notifications (course date added, room/time changed, new grade) | `{content:[{id, title, body, type:"STUDENT", read, created, clickActionUrl}], page:{…}}` / `{messageCount, unreadMessageCount}` | `VERIFIED-AUTH` |
| M17 | `GET /api2/news?page&size`, `/api2/proclamations`, `/api2/student/fee`, `/api2/course/filter`, `/api2/organization/faculties` | News, Sponsionen, fee status, curricula list | see capture summary | `VERIFIED-AUTH` |
| M18 | `GET /api2/init`, `/assets/config/feature-flags.json`, `/ngsw.json` | App bootstrap (Angular service worker) | – | `VERIFIED-AUTH` |

**`NEVER` (myJKU)**: `PUT /api2/messages/read` (opening the bell marks all read, `VERIFIED-AUTH`),
notification/push/e-mail-topic settings, calendar-abo create/reset, course or exam
(de)registration, evaluations, attendance check-in, `eprint` document generation, `/Shibboleth.sso/Logout`.

---

## 3. KUSSS (`https://www.kusss.jku.at/kusss/`)

Struts `*.action`, **ISO-8859-1**, German. Session = SP cookies (`JSESSIONID`, `_shibsession_*`).

| # | Method + URL | Purpose | Notes | Status |
|---|---|---|---|---|
| K1 | `GET published-calendar.action?token=<redacted>&lang=de` | **Timetable + exam dates feed, token only (no cookies)** | `text/calendar;charset=UTF-8`, ~100 KB, 342 events spanning ~1 year (see §3.1) | `VERIFIED-AUTH` (`feeds_probe`) |
| K2 | `GET ical-multi-form-sz.action` | "Terminexport" page showing the existing link | table *Create / Delete · Kalenderabo Link (URL) · Copy* | `VERIFIED-AUTH` |
| K3 | `POST ical-multi-sz.action` (`selectAll`, `export`) | One-off ICS download | session | `VERIFIED-AUTH` (form) |
| K4 | `GET gradeinfo.action` (+ `POST` `months`) | Grades (fallback to M8) | sections *Vorläufige LV-Beurteilungen · LV-Beurteilungen · Sonstige · Anerkannte · Prüfungen*; columns *Datum, Titel, Note, Kurzbez., Typ, ECTS, SWSt, SKZ* | `VERIFIED-AUTH` |
| K5 | `GET listmystudentlvas.action` | My LVAs (fallback to M5) | *LVA-Nr., Titel, Typ, ECTS, SSt., Nächster Termin, LeiterIn, SKZ, Prüfungen, Evaluierung* | `VERIFIED-AUTH` |
| K6 | `GET assignment-results.action` | Registrations + allocations | *…Anmeldeschluss…*, *Status, Warte-bonus, Abmeldefrist* | `VERIFIED-AUTH` |
| K7 | `GET szexaminationlist.action`, `POST szsearchexam.action?search=true&searchType=…` | Exam registrations + search (fallback to M10) | *Prüfung, Datum, Zeit/Ort, SKZ, An-/Abmelden* | `VERIFIED-AUTH` |
| K8 | `GET studentsettings.action?set.studentsettings.tabbedPanel.selectedTab=studies` | Studies (fallback to M13) | *SKZ, Studienrichtung (Version), StEOP [Fassung], Status, Beginn, Ende* | `VERIFIED-AUTH` |
| K9 | `GET timetable-view.action`, `timetable-start.action?next&prev&currdiff` | HTML week grid | fallback only | `VERIFIED-AUTH` |
| K10 | `GET steopinfo.action`, `subjectProclamation.action`, `studentwelcome.action` | StEOP, proclamations, landing | – | `VERIFIED-AUTH` |

**`NEVER` (KUSSS)**: `examinationreg.action`, `examinationregunreg.action` (exam (de)registration,
with a hidden `token`), `ical-multi-form-sz.action` with `doCreate`/`doDelete`,
course (de)registration from `assignment-results`/`lvaregistrationlist`, `timetable-edit.action`,
**`disenroll-study.action`** (linked from the welcome page), `logout-confirm.action`, `set-locale.action`.

### 3.1 KUSSS iCal content (K1)

```text
UID:at-jku-kusss-coursedate-…   (326)       UID:at-jku-kusss-exam-…   (16)
SUMMARY:<Title> / <Lecturer> / (<LVA-Nr>/<Term>)        exams: 4 " / "-separated parts
LOCATION:HS 1 | K 034D | S2 053 | MT 226/1 | BA 9908 … (room format examples)
DTSTART;TZID=Europe/Vienna / DTEND, X-GWSHOW-AS, DESCRIPTION (97)
(RDATE/RRULE occur only inside VTIMEZONE: every event is a single occurrence with its own UID)
```

**There is no `STATUS` and no `SEQUENCE`** (`VERIFIED-AUTH`). The brief's assumption that
cancellations arrive as `STATUS:CANCELLED` + `SEQUENCE` bumps is wrong for this feed.
Cancellations and changes are derived by diffing snapshots per stable `UID`:
UID gone → *cancelled/removed*; `DTSTART`/`DTEND` changed → *moved*; `LOCATION` changed → *room change*.
myJKU messages (M16) mention added dates and room/time changes (50 of 100 unique messages, by
keyword), but **none of the 100 mentioned a cancellation**, so they can't confirm cancellations.

---

## 4. Moodle (`https://moodle.jku.at`)

Moodle **5.1**, cookie `MoodleSessionjkuSessionCookie`, 4 h session timeout, guest access on
(authenticated only if `/my/` has `/login/logout.php?sesskey=`). Upgrades pause it in February and August.

| # | Method + URL | Purpose | Status |
|---|---|---|---|
| D1 | `POST /lib/ajax/service-nologin.php?info=tool_mobile_get_public_config` | Site config (`enablemobilewebservice=0`, `typeoflogin=2`, `guestlogin=1`) | `VERIFIED-LIVE` |
| D2 | `GET /admin/tool/mobile/launch.php?service=moodle_mobile_app…` | Mobile WS token | **`REJECTED`** (404 `servicenotavailable`) |
| D3 | `POST /lib/ajax/service.php?sesskey=<redacted>&info=<fn>` body `[{"index":0,"methodname":"<fn>","args":{…}}]` | **Main data path** (session + `sesskey`); works from `httpx` | `VERIFIED-AUTH` |
| D4 | `POST /calendar/export.php` (`sesskey`, `_qf__core_calendar_export_form=1`, `events[exportevents]=all`, `period[timeperiod]=recentupcoming`, `export`) → 303 → `GET /calendar/export_execute.php?userid=<pii>&authtoken=<redacted>&preset_what=all&preset_time=recentupcoming` | **Deadline feed, token only** (`text/calendar`; `CATEGORIES` = `<term><LVA numbers>`, e.g. the made-up `2030W123456/7`) | `VERIFIED-AUTH` (`feeds_probe`) |
| D5 | `GET /pluginfile.php/{n}/mod_resource/content/{n}/<file>` | File download | `VERIFIED-AUTH` |
| D6 | `GET /message/output/popup/notifications.php`, `/grade/report/user/index.php`, `/course/view.php`, `/mod/*/view.php` | HTML pages | `VERIFIED-AUTH`, **not used for sync** (view events, see below) |
| D7 | `GET /mod/resource/view.php?id=<cmid>&redirect=1`, `GET /mod/folder/view.php?id=<cmid>` | Course file download, **only after the owner confirms it per course** (logs "viewed") | `VERIFIED-AUTH` (Moodle 5.1 source, then live 2026-12-04), see §9 |

**AJAX functions seen in the capture** (all read-only, `VERIFIED-AUTH`):

| Function | Args | Use in JKU Hub |
|---|---|---|
| `core_course_get_enrolled_courses_by_timeline_classification` | `classification, limit, offset, sort, customfieldname, customfieldvalue, requiredfields` | course list (`id, fullname, shortname, idnumber, viewurl, progress, startdate, enddate, coursecategory`) |
| `core_calendar_get_action_events_by_timesort` | `timesortfrom, timesortto, limitnum, limittononsuspendedevents` | deadlines inbox |
| (note) | course paging is unreliable: with `limit:50` the first page held all courses and later offsets repeated some, so `limit:0` is used | `VERIFIED-AUTH` 2026-11-29 |
| (note) | the timeline also lists Zoom meetings (`modulename: zoom`, not actionable); they are not deadlines | `VERIFIED-AUTH` 2026-11-29 |
| `core_courseformat_get_state` | `courseid` | course sections + activities (file list, new materials) |
| `message_popup_get_popup_notifications` | `useridto, limit, offset` | Moodle notifications |
| `block_recentlyaccesseditems_get_recent_items`, `core_get_user_dates`, `core_get_string`, `core_get_fragment` | – | not needed |
| forum discussions / posts, grade items | – | `TODO` (M2): find an AJAX-enabled read function, else accept HTML |

**Side-effect rule**: Moodle logs every request and lecturers see activity reports. Opening
`mod/*/view.php` fires "viewed" events and can tick view-based completion. JKU Hub syncs via
AJAX functions and the export feed only, and downloads files via `pluginfile.php`, never by
visiting activity pages automatically. The one exception is the per-course file download the
owner starts and confirms in the UI (§9). **`NEVER`**: `tiny_autosave_*`, any `*_submit*`,
`*_set_*`, `*_update_*`, `core_courseformat_update_course`, quiz `startattempt.php`, forum posting.

Other instance: `moodle.risc.jku.at` (local RISC accounts, mobile WS on). The connector takes
`wwwroot` and cookie name as config.

---

## 5. Mensa

| Source | Format | Auth | Status |
|---|---|---|---|
| `GET https://menu.jku.at/api/menus` | JSON `[{restaurant:{name,…}, menu:{restaurantMenuGroups:[{name, dishes:[{name,…}]}]}, menuTypes:[…]}]`. Called by myJKU's own Cockpit widget. | **none** | `VERIFIED-AUTH` (no auth header, no cookie) |
| `GET https://backend.mensen.at/api?query=…` (WPGraphQL, `standort/mensa-jku`) | JSON (menu plan as an embedded JSON string + PDF link) | none | `VERIFIED-LIVE` (fallback) |
| KHG `https://www.dioezese-linz.at/khg/mensa/menueplan`, Raab `http://www.sommerhaus-hotel.at/de/linz#speiseplan` | HTML | none | `VERIFIED-LIVE` |
| OpenMensa canteens 1092 / 1141 / 1129 | JSON | none | `VERIFIED-LIVE` (alternative) |

## 6. Curriculum, rooms, video

| Item | Source | Status |
|---|---|---|
| Studienhandbuch | `https://studienhandbuch.jku.at/` (public HTML; curricula at `/curr/{n}`, texts at `/text/{n}`); myJKU M5 links per course via `studienhandbuchUrl` | `VERIFIED-AUTH` (index) / `TODO` (curriculum page structure) |
| Owner's curriculum | read from M13 at runtime (programme, Studienplan version, StEOP version); not recorded here | `VERIFIED-AUTH` |
| Rooms | No room finder. Hand-curated prefix table (K, KG, T, HT, HG, MT, S2–S5, P, TE, J, MZ, UC, B, BA, HF, LC/LP, MI, HP, PE, KHG, ESH…) → building page + PDF plan; HS aliases (HS 1 = K 041B, …) | `FROM-DOCS` |
| Video | `opencast.jku.at`, `stream.jku.at`, `media.jku.at`, `download.jku.at`: link out only | `VERIFIED-LIVE` |

## 7. Findings from building milestone 2 (2026-11-30)

| Finding | Evidence |
|---|---|
| Course titles and codes are in `courseClassVariant`; `courseClass.name`/`shortName` only name the type | captured data |
| Recognised courses have type `RECOGNIZED_COURSE_CERTIFICATE` and no `courseNr` | captured data |
| `maxRegistrationsIndicator` is true exactly for the exam that was full; the limit is `maxRegistrations` | captured data (9 exams) |
| `examRegistrationState`: only `SIGNON` and null seen. Read as "registered"/"not registered", other values are shown as unknown | captured data, meaning **assumed** |
| `studyPartCode` is only the last part of the programme code (`521` of `UK 033/521`); the single study option is not marked preferred | captured data |
| Studienhandbuch `/curr/{n}` lists all versions of a programme, modules add up to 180 ECTS; all positive grades match by title and type if VO and VL count as the same type, with equal ECTS | public page + captured data |
| Zoom timeline entries: `timesort` is the start, `timeduration` the length | captured data |
| Moodle notifications were empty for this account, so they can't deliver announcements | captured data |
| `core_courseformat_get_state` gives activity pages, not file addresses. It probably updates "last access to course" | shapes / **not verified** |

## 8. Findings from building milestone 3 (2026-12-04)

| Finding | Evidence |
|---|---|
| `menu.jku.at/api/menus` is loaded by myJKU's start page (XHR, origin `https://my.jku.at`, CORS `*`, no login) | captured data |
| On two Friday afternoons (27 Nov, 4 Dec) "JKU Mensa" had no dishes, KHG and Teichwerk had. Whether JKU Mensa publishes here at all is **open**; fallback: `backend.mensen.at` | live |
| Studienhandbuch course pages: heading `[ CODE ] TYPE Title`, label/value rows inside `div.contentcell`; three sampled pages had no prerequisite field | live, public |

---

## 9. Moodle course files (per course, only after the owner confirms; 2026-12-04)

Verified in Moodle **5.1**'s source (`MOODLE_501_STABLE`, `public/mod/resource/view.php`,
`public/mod/resource/locallib.php`, `public/mod/folder/view.php`, `public/mod/folder/lib.php`),
then **confirmed live** by the owner's first download of a course on 2026-12-04 (`VERIFIED-AUTH`;
counts and names not recorded).

| # | Method + URL | Auth | Answer | Side effect |
|---|---|---|---|---|
| F1 | `GET /my/`, then `POST /lib/ajax/service.php?sesskey=<redacted>&info=core_courseformat_get_state` args `{"courseid": {n}}` | session | the course's sections and activities (`cm[]`: `id`, `name`, `module`, `uservisible`, `url`) | "last access to course" |
| F2 | `GET /mod/resource/view.php?id={n}&redirect=1` | session | `303` → `https://moodle.jku.at/pluginfile.php/{n}/mod_resource/content/{n}/<file>` for a student, whatever the display setting (`redirect=1` skips the embed/popup page). No file: `200` HTML page | event **"course module viewed"**; ticks completion if it is "view" |
| F3 | `GET /pluginfile.php/{n}/mod_resource/content/{n}/<file>` | session | `200` the file (any type) | none beyond F2 |
| F4 | `GET /mod/folder/view.php?id={n}` | session | `200` HTML with one `<a href="…/pluginfile.php/{n}/mod_folder/content/0/<path>/<file>[?forcedownload=1]">` per file (subfolders as path segments, each percent-encoded). A folder set to "show on course page" answers `303` → `/course/view.php?id={n}` instead | event **"course module viewed"**; completion |
| F5 | `GET /pluginfile.php/{n}/mod_folder/content/0/<path>/<file>` | session | `200` the file | none beyond F4 |
| – | `GET /mod/folder/download_folder.php?id={n}` | – | ZIP of the folder | **not used** (logs "folder downloaded", builds a ZIP on the server) |
| – | `GET /course/view.php?id={n}` | – | course page | **not used** (stays on the deny-list; inline folders are reported instead) |

Example shapes (made up): F2 → `Location: https://moodle.jku.at/pluginfile.php/123/mod_resource/content/4/Folie%201.pdf`;
F4 link → `https://moodle.jku.at/pluginfile.php/124/mod_folder/content/0/L%C3%B6sungen/Blatt%201.pdf?forcedownload=1`.

How JKU Hub uses them (`backend/files/`):

- Only after the owner clicks the course's download button **and** confirms the dialog
  (`POST /api/courses/{key}/files` with `confirm: true`). Never on a schedule, never in the background sync.
- Only the download client may open F2 and F4 (`policy.check(..., activity_views=True)`), and only
  in exactly these shapes: Moodle's host, HTTPS, no port, no user info, no fragment, `id` a plain
  number, `redirect=1` for resources and nothing else in the query. Every other `mod/*/view.php`,
  the course page and `download_folder.php` stay refused for every client. Every redirect hop is
  checked again.
- F1 first: if the session has expired, the job stops before any page is opened.
- Only `resource` and `folder` activities the user can see (`uservisible`), in page order; never
  quizzes, assignments, forums, pages or URLs. Only links on Moodle's own host in the exact
  pluginfile shapes above are fetched from a folder page; the folder intro (`mod_folder/intro`) is ignored.
- Same rate limits and back-off as the sync (one request at a time, delay plus jitter, retry on
  5xx/429 then stop). One download at a time. Files over 1 GiB are skipped. A file is streamed to a
  hidden `.part` file, then moved into place.
- Each opened resource or folder is remembered (table `downloadedfile`), so the next run opens only
  activities never downloaded before, unless the owner asks to fetch all again.
