# JKU Hub HTTP API (milestones 1 and 2)

Served by FastAPI at `http://127.0.0.1:8321`. The SvelteKit static build is served from `/`,
the API from `/api`. All JSON. Datetimes are ISO 8601 **with offset, in Europe/Vienna**
(e.g. `2026-11-27T10:15:00+01:00`). Dates are `YYYY-MM-DD`.

## Auth (local UI password)

Every `/api/*` route except `GET /api/session` and `POST /api/login` requires the session cookie
`jkuhub_session` (HttpOnly, SameSite=Strict). Without it: `401 {"detail": "not authenticated"}`.
State-changing requests must send `Content-Type: application/json`.

| Method + path | Body | Response |
|---|---|---|
| `GET /api/session` | – | `{"authenticated": bool, "password_set": bool}` |
| `POST /api/login` | `{"password": str}` | `204` + cookie, or `401 {"detail": "wrong password"}`, `429` after too many attempts |
| `POST /api/logout` | – | `204` |

If `password_set` is false, the UI shows: "Set a UI password first: `jku-hub set-ui-password`".

## Types

```ts
type Room = {
  raw: string;               // "HS 18"
  code: string | null;       // "HS 18" or "K 034D"
  building_prefix: string | null;  // "K"
  building_name: string | null;    // "Keplergebäude"
  map_url: string | null;
  alias: string | null;
};

type EventStatus = "scheduled" | "cancelled" | "moved" | "room_changed" | "new";

type Event = {
  id: number;
  kind: "course" | "exam" | "other";
  title: string;
  lva_nr: string | null;      // "353.020"
  course_type: string | null; // "VO" | "UE" | "KV" | ...
  lecturer: string | null;
  start: string; end: string; // ISO with offset
  location: string | null;
  room: Room | null;
  status: EventStatus;        // "cancelled" = removed from KUSSS after it was first seen
  change: Change | null;      // latest unseen-or-recent change for this event, if any
  source: string;             // "kusss-ical"
};

type ChangeKind = "added" | "removed" | "moved" | "room_changed" | "restored" | "updated";

type Change = {
  id: number;
  kind: ChangeKind;
  item_type: "event" | "deadline" | "grade" | "exam" | "activity";
  item_id: number;
  title: string;              // event/deadline title at detection time
  detected_at: string;
  old: { start?: string; end?: string; location?: string | null; due?: string; grade?: string; ects?: number; registration_state?: string | null; module?: string } | null;
  new: { start?: string; end?: string; location?: string | null; due?: string; grade?: string; ects?: number; registration_state?: string | null; module?: string } | null;
};

type Deadline = {
  id: number;
  title: string;
  module: "assign" | "quiz" | "checkmark" | "lesson" | "workshop" | "forum" | "other";
  course_name: string | null;
  lva_nrs: string[];
  due: string;
  url: string | null;         // opens Moodle
  done: boolean;              // local flag
  hidden: boolean;            // local flag
  overdue: boolean;
  moodle_open: boolean | null; // true: in Moodle's timeline; false: was, no longer (submitted or closed); null: plain calendar entry
  first_seen_at: string;
  source: string;
};

type ConnectorHealth = "ok" | "degraded" | "auth_required" | "broken" | "never_run";

type Connector = {
  name: string;               // "kusss-ical"
  label: string;              // "KUSSS timetable (iCal)"
  health: ConnectorHealth;
  last_success_at: string | null;
  last_error: string | null;  // human-readable, safe to show
  last_error_at: string | null;
  next_run_at: string | null;
  running: boolean;
};
```

## Milestone 2 types

`CourseKey` is `"<term>-<LVA number>"`, e.g. `"2030W-123.456"`. It identifies a course across KUSSS,
myJKU and Moodle and is the URL of its page (`/courses/2030W-123.456`). `Event`, `Deadline`,
`Grade` and `Exam` carry `course_key: string | null` (null: no known course).

```ts
type Grade = {
  id: number; title: string; course_type: string | null; lva_nr: string | null;
  term: string | null; course_key: string | null;
  grade: string; grade_short: string | null;   // as given by JKU
  numeric: boolean; positive: boolean; counts_for_average: boolean;
  ects: number; graded_on: string;             // YYYY-MM-DD
  recognised: boolean;                         // recognised from elsewhere
  module: string | null;                       // curriculum module, null if not matched
  first_seen_at: string;
};

type Average = { value: number | null; ects: number; count: number };   // ECTS-weighted

type CurriculumModule = {
  name: string; ects_required: number; ects_done: number;
  courses: { title: string; course_type: string | null; ects: number;
             status: "done" | "current" | "open"; course_key: string | null }[];
};

type Progress = {
  programme: string | null;        // "Informatik"
  version: string | null;          // "2030W"
  ects_total: number | null;       // null until the curriculum is known
  ects_done: number;               // sum over all positive grades
  unmatched: Grade[];              // positive grades that match no curriculum entry
  modules: CurriculumModule[];
  steop: { state: string | null; done: number | null; required: number | null /* ECTS */ } | null;
  as_of: string | null;
};

type Exam = {
  id: number; title: string; lva_nr: string | null; term: string | null; course_key: string | null;
  course_type: string | null; start: string; end: string | null;
  location: string | null; room: Room | null; mode: string | null;
  registered: boolean | null;      // true: myJKU reports SIGNON; false: no state; null: unknown state
  registration_state: string | null;   // raw value from myJKU
  registration_begin: string | null; registration_end: string | null; unregister_deadline: string | null;
  registrations: number | null; max_registrations: number | null;
  status: EventStatus; change: Change | null;
};

type TermDates = { term: string; kind: string; label: string; start: string; end: string };  // YYYY-MM-DD, end inclusive

type CourseSummary = {
  key: string; term: string; lva_nr: string; title: string; course_type: string | null;
  ects: number | null; lecturers: string[]; moodle_url: string | null;
  next_event: Event | null; open_deadlines: number; grade: string | null;
};

type Activity = { id: number; name: string; module: string; url: string | null; first_seen_at: string; is_new: boolean /* appeared in the last 7 days */ };

type CourseDetail = CourseSummary & {
  hours_per_week: number | null;
  events: Event[]; exams: Exam[]; deadlines: Deadline[]; grades: Grade[];
  sections: { title: string | null; activities: Activity[] }[];
  content_as_of: string | null;    // last successful Moodle content sync
};

type SearchHit = { kind: "course" | "event" | "deadline" | "exam" | "grade" | "activity";
  id: number; title: string; subtitle: string; course_key: string | null; url: string | null };
```

Rules the UI must follow: JKU Hub never registers for exams or courses; "Register" opens the official
page (`https://www.kusss.jku.at/kusss/szsearchexam.action` or myJKU) after a confirmation. The average and
the curriculum progress are JKU Hub's own calculations and must be labelled "unofficial".
Opening a Moodle activity is the user's click (new tab); the app never loads one itself.

## Endpoints

| Method + path | Response |
|---|---|
| `GET /api/today` | `{ now: string, next_event: Event \| null, minutes_until_next: number \| null, today: Event[], deadlines_72h: Deadline[], new_since_last_visit: { changes: Change[], deadlines: Deadline[] }, last_visit_at: string \| null }` |
| `POST /api/visit` | `204`. Marks "now" as the last visit (the UI calls it ~5 s after Today has rendered). |
| `GET /api/week?start=YYYY-MM-DD` | `{ week_start: string, days: { date: string, events: Event[] }[], changes: Change[] }`. `start` defaults to this week's Monday; days are Mon–Sun; cancelled events are included with `status: "cancelled"`. `changes` lists changes of the last 7 days to events in that week, including classes moved out of it. |
| `GET /api/deadlines?include_done=false&include_hidden=false` | `Deadline[]`, sorted by `due` (overdue first, then soonest). Meetings (Zoom) are never listed. |
| `PATCH /api/deadlines/{id}` | body `{ done?: boolean, hidden?: boolean }` → `Deadline` |
| `GET /api/connectors` | `Connector[]` |
| `POST /api/sync` | body `{ connector?: string }` → `202 { started: string[] }`. Runs in the background; poll `/api/connectors`. |
| `POST /api/auth/relogin` | `202`. Opens a headed browser **on the machine running JKU Hub** for a manual JKU login (used when health is `auth_required`). `409` if a login is already open. If it fails, the affected connectors get `last_error` starting with `manual login failed:`. |
| `GET /api/health` | `{ status: "ok", version: string }` (no auth; for docker healthchecks) |

Notes: `next_event` is the next class that has not started; `include_done=true` also returns past entries; restored events have status `new`; `room.code` is the room number and `room.alias` the Hörsaal (e.g. "HS 1").

Milestone 2 (all need the session cookie):

| Method + path | Response |
|---|---|
| `GET /api/grades` | `{ grades: Grade[] (newest first), average: Average, average_by_term: { term: string, average: Average }[], as_of: string \| null }` |
| `GET /api/progress` | `Progress` |
| `GET /api/exams?past=false` (`true`: past ones too; otherwise only exams that are not over) | `{ exams: Exam[] (by start), term_dates: TermDates[] (running and future, by start), as_of: string \| null }` |
| `GET /api/courses?term=2030W` | `{ terms: string[] (newest first), term: string \| null, courses: CourseSummary[] }`; `term` defaults to the current one |
| `GET /api/courses/{key}` | `CourseDetail` or 404 |
| `GET /api/news?before=<id>&limit=50` | `{ changes: (Change & { course_key: string \| null, url: string \| null })[] (newest first), next_before: number \| null, last_visit_at: string \| null }` |
| `GET /api/search?q=…` | `SearchHit[]` (max 50; at least 2 characters, otherwise `[]`) |

## Milestone 3

```ts
type Dish = { name: string; sides: string | null; prices: { label: string | null; price: number }[]; allergens: string[]; category: string | null };
type Restaurant = { name: string; closed_reason: string | null; groups: { name: string; dishes: Dish[] }[] };

type Hall = { name: string; code: string | null; building_name: string | null; map_url: string | null };
type Building = { prefix: string; name: string; map_url: string | null };

type PlanCourse = { title: string; course_type: string | null; ects: number; page_id: number | null;
  status: "done" | "current" | "open"; course_key: string | null; planned_term: string | null; plan_id: number | null };
type Planner = {
  programme: string | null; version: string | null;      // null: curriculum not known yet
  current_term: string; terms: string[];                 // current term and the next 7
  modules: { name: string; ects_required: number; ects_done: number; ects_planned: number; courses: PlanCourse[] }[];
  by_term: { term: string; ects: number }[];             // planned ECTS per term
};
type CourseInfo = { page_id: number; title: string; code: string | null; url: string;
  fields: { label: string; text: string }[];             // as given by the Studienhandbuch
  prerequisites: string | null;                          // raw text, never judged
  fetched_at: string };

type StudySession = { id: number; course_key: string | null; course_title: string | null; note: string | null;
  started_at: string; ended_at: string | null; minutes: number };
type Timer = { running: StudySession | null; today_minutes: number; week: { date: string; minutes: number }[];
  by_course: { course_key: string | null; title: string | null; minutes: number }[];   // last 30 days
  sessions: StudySession[] };                            // newest first, max 50
```

| Method + path | Body | Response |
|---|---|---|
| `GET /api/mensa` | – | `{ restaurants: Restaurant[], as_of: string \| null }` |
| `GET /api/rooms` | – | `{ halls: Hall[], buildings: Building[] }` |
| `GET /api/rooms/lookup?q=S3 048` | – | `Room \| null` |
| `GET /api/planner` | – | `Planner` |
| `POST /api/planner/items` | `{ term, title, course_type }` | `201 { id }`; `404` not in the curriculum, `409` already planned, done or current |
| `PATCH /api/planner/items/{id}` | `{ term }` | `204` |
| `DELETE /api/planner/items/{id}` | – (JSON content type) | `204` |
| `GET /api/planner/courses/{page_id}` | – | `CourseInfo`; `404` unless the page belongs to the own curriculum; `503` if the Studienhandbuch is unreachable. One public request the first time, then stored for 90 days |
| `GET /api/timer` | – | `Timer` |
| `POST /api/timer/start` | `{ course_key?, note? }` | `201 StudySession`; `409` if one is running; `404` unknown course |
| `POST /api/timer/stop` | `{}` | `200 StudySession`; `409` if none is running |
| `DELETE /api/timer/sessions/{id}` | – (JSON content type) | `204` |

Plan and study times are local only. Sessions shorter than one minute count as 0 minutes; a session
counts at most 12 hours (also while it is still running) and is cut to 12 hours when it is stopped.
`today_minutes`, `week` (the last 7 days including today) and `by_course` (last 30 days) include a running
session; a session counts for the day it started. A course listed in several modules is shown as planned in
each listing but counted once. `422` for a term outside `terms` or for too long text (`q` 60, `title` 300,
`note` 200 characters). Mensa has no menu date: `as_of` is when it was fetched.

## Milestone 3, part 2: calendar feed, notifications, settings

```ts
type Settings = {
  feed: { enabled: boolean; path: string | null };      // e.g. "/feed/<secret>.ics"; null when disabled
  notifications: { configured: boolean; target: string | null;   // "ntfy.example.org/jkuhub-…" (never a token)
                   details: boolean; last_sent_at: string | null; last_error: string | null; refused: string | null };
  moodle_content: boolean;
};
```

| Method + path | Body | Response |
|---|---|---|
| `GET /api/settings` | – | `Settings` |
| `POST /api/feed/rotate` | `{}` | `200 { path }`: a new secret link; the old one stops working |
| `POST /api/feed/disable` | `{}` | `204` |
| `GET /feed/{secret}.ics` | – | **no UI login** (calendar apps cannot log in): `text/calendar` with classes (cancelled ones as `STATUS:CANCELLED` while they are recent), exams, open Moodle deadlines, Zoom meetings and registration periods; `404` for any other secret |
| `POST /api/notifications/test` | `{}` | `204` sent; `409` not configured; `502 { detail }` the ntfy server refused or is unreachable |

Everything in this section is off until switched on, and none of it sends anything to JKU.
The feed link is a secret: anyone who has it can read the calendar. Rotating it is the way to revoke it.

## Chat (the assistant)

Claude answers questions about the owner's data through Anthropic's API, with the owner's own key
(`jku-hub set-anthropic-key`; docs/decisions.md, "AI-first"). Off until a key is stored. The model
can only **read** JKU Hub's data, through tools that return what the pages show (today, week,
deadlines, exams, grades, study progress, courses, a course, what's new, search, Mensa, study plan,
study time, rooms, sync status). It cannot change anything, at JKU or in JKU Hub.

```ts
type ChatStatus = {
  enabled: boolean;            // an Anthropic API key is stored
  model: string;               // e.g. "claude-opus-5-5" (JKU_HUB_CHAT_MODEL)
  setup: string | null;        // when not enabled: what to do, e.g. "Run jku-hub set-anthropic-key …"
  usage_month: {               // this calendar month (Europe/Vienna), all threads, also deleted ones
    answers: number; input_tokens: number; output_tokens: number;
    cache_read_tokens: number; cache_write_tokens: number;
  };
};
type ChatThreadInfo = { id: number; title: string; updated_at: string };
type ChatTurn =
  | { role: "user"; text: string; at: string }
  | { role: "assistant"; text: string;         // Markdown subset: paragraphs, lists, **bold**, *italic*, `code`, headings, links
      tools: string[];                         // labels of the tools that ran, in the order first used, e.g. ["Deadlines", "Exams"]
      notice: string | null;                   // e.g. "The answer was cut off." / "Claude declined to answer this."
      at: string };
type ChatThread = { id: number; title: string; turns: ChatTurn[] };   // a question may have no answer (failed or stopped)

// POST /api/chat/ask answers with one JSON object per line (application/x-ndjson):
type ChatEvent =
  | { type: "thread"; id: number; title: string }   // always the first line (a new thread is created when thread_id is null)
  | { type: "tool"; label: string }                 // the model reads data now, e.g. "Deadlines" (once per label; none for a read that never runs)
  | { type: "text"; text: string }                  // the next piece of the answer; append in order
  | { type: "notice"; text: string }                // shown under the answer, e.g. cut off or declined
  | { type: "error"; message: string }              // the answer failed; the question stays saved, the partial answer does not
  | { type: "done" };                               // always the last line, also after an error
```

| Method + path | Body | Response |
|---|---|---|
| `GET /api/chat` | – | `ChatStatus` |
| `GET /api/chat/threads` | – | `ChatThreadInfo[]`, most recently used first, at most 100 |
| `GET /api/chat/threads/{id}` | – | `ChatThread`; `404` |
| `DELETE /api/chat/threads/{id}` | `{}` | `204`; `404` |
| `POST /api/chat/ask` | `{ thread_id?: number \| null; question: string }` (1–4000 characters) | `200` stream of `ChatEvent` lines; `409 { detail }` no key stored, or another question is still being answered; `404` no such thread; `422` empty or too long |

Tool labels: `Today`, `Week`, `Deadlines`, `Exams`, `Grades`, `Study progress`, `Courses`, `Course`,
`What's new`, `Search`, `Mensa`, `Study plan`, `Study time`, `Rooms`, `Sync status`.
Text pieces of separate answer blocks (before and after the model read data) arrive joined by a
blank line, exactly as `ChatTurn.text` stores them. Closing the stream (a Stop button) stops the
answer: the connection to Anthropic is closed at once, also while Claude is still thinking and
nothing new is shown, so Anthropic stops generating. What Claude was still writing is not saved, the
question is. At most 8 rounds of reading data per question; the last round must answer.

A question without an answer (stopped or failed) and a declined answer stay in the thread but are
not sent to Claude again with later questions. A cut-off answer is sent again as context (a data
read it had asked for gets a "not run" error result). Usage is counted per calendar month
(Europe/Vienna) in its own table, so deleting a conversation keeps its usage; `answers` counts every
answer that ended, also a cut-off or declined one.

## Moodle file downloads (per course, only on request)

Downloading a file means opening its page in Moodle, exactly as a click would. Moodle records each
opened resource and folder as **viewed** (lecturers can see this), may tick "done" where an
activity's completion is "view", and updates "last access to course". So nothing is ever
downloaded without the owner's explicit confirmation, and never on a schedule.

```ts
type DownloadedFile = {
  path: string;           // relative to the course folder, "/"-separated, e.g. "Folie 1.pdf", "Übungen/Blatt 1.pdf"
                          // (relative to JKU_HUB_FILES_DIR if the course was renamed in Moodle since)
  activity: string;       // Moodle name of the resource or folder it came from
  size: number;           // bytes
  downloaded_at: string;
  on_disk: boolean;       // false: the file was deleted or moved on this computer
};
type MoodleFiles = {
  moodle_course_id: number;
  name: string;           // Moodle course name
  folder: string;         // absolute path on this computer, e.g. C:\Users\…\Uni\2026W\<course>
  files: DownloadedFile[];   // sorted by path
};
type DownloadJob = {
  id: number; course_key: string;
  state: "running" | "done" | "stopped" | "failed";
  started_at: string; finished_at: string | null;
  opened: number;         // Moodle pages opened so far (each one counts as "viewed")
  downloaded: number;     // files written (new or changed)
  unchanged: number;      // files fetched again but identical to the copy on disk
  current: string | null; // name of the activity being fetched
  problems: string[];     // per-item problems; the job goes on (at most 50)
  error: string | null;   // why the job failed or stopped early, e.g. "JKU login needed"
};
```

| Method + path | Body | Response |
|---|---|---|
| `GET /api/courses/{key}/files` | – | `{ courses: MoodleFiles[]; job: DownloadJob \| null; busy_with: string \| null }`. `courses` is empty when the course has no Moodle course; `job` is the latest job of this course since the app started; `busy_with` is the course key of a download running for **another** course |
| `POST /api/courses/{key}/files` | `{ confirm: true, again?: boolean }` | `202 { job }`. Without `again`, only resources and folders never downloaded before are opened; `again: true` opens all of them again (to get changed files). `400` without `confirm: true` (only a JSON `true` counts: `"yes"` or `1` give `422`); `404` no Moodle course for this key; `409` a download is already running |
| `POST /api/files/stop` | `{}` | `204`: the running job stops after the current file (`state: "stopped"`) |

Only resources (files) and folders are fetched. A folder that Moodle shows inline on the course
page is reported as a problem (its files would need the course page). Files are saved under
`JKU_HUB_FILES_DIR` (default `~/Uni`) as `<term>/<Moodle course name>/<file>`; a folder's files go
into a subfolder with the folder's name. A file changed on this computer is never overwritten: the
new version is saved next to it as `name (2).ext`. Without `again`, a resource or folder that gave
no file last time (file missing, folder shown inline) is opened again, and new files inside an
already downloaded folder are only fetched with `again`.

## Errors

`403` = cross-origin request, `415` = not JSON.

`4xx/5xx` bodies are `{ "detail": string }` with a human-readable message. The UI shows connector
errors from `GET /api/connectors` (`last_error`), never stack traces.
