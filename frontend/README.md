# JKU Hub frontend

SvelteKit (Svelte 5) single-page app, TypeScript strict, Tailwind. `npm run build` writes static
files to `build/`; FastAPI serves them and answers unknown paths with `index.html`.
`JKU_HUB_BUILD_DIR` builds into another folder, whose contents are replaced. Use it to try a build
while a server is serving `build/`.
The HTTP contract is [`../docs/api.md`](../docs/api.md).

```powershell
npm ci
npm run dev        # http://127.0.0.1:5173, forwards /api and /feed to http://127.0.0.1:8321
npm run check      # types
npm run lint       # prettier + eslint
npm run test       # vitest
npm run build
```

Set `JKU_HUB_API` to forward `/api` and `/feed` somewhere else.

## Without a backend

```powershell
npm run mock                                     # invented data on http://127.0.0.1:8399
$env:JKU_HUB_API = 'http://127.0.0.1:8399'; npm run dev
```

The password is `mock`. `node dev/mock-api.mjs --serve build` also serves the built app. The head of
[`dev/mock-api.mjs`](dev/mock-api.mjs) lists switches for failures and other states; its grades,
exams, courses and news are in [`dev/mock-study.mjs`](dev/mock-study.mjs), its Mensa, rooms, plan
and study times in [`dev/mock-campus.mjs`](dev/mock-campus.mjs), its settings, calendar feed,
notifications (with their switches) in [`dev/mock-settings.mjs`](dev/mock-settings.mjs), its Moodle
file downloads (with their switches, e.g. `{"files": "running"}`) in [`dev/mock-files.mjs`](dev/mock-files.mjs), its chat with
Claude (canned, streamed answers; switches `{"chat": "no-key"}`, `"busy"`, `"stream-error"`,
`"refusal"`, `"cut-off"`, `"malformed"`, `"slow"`) in [`dev/mock-chat.mjs`](dev/mock-chat.mjs). `{"down": true}` makes it stop
answering, like a backend that is not running. The app never imports any of them (eslint enforces
that).

## Layout

| Path                  | Contents                                                                                                                                                                              |
| --------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `src/lib/*.ts`        | Pure logic with unit tests: Vienna time, week layout, urgency, wording, grades, exams, search, news feed, planner, Mensa, rooms, timer, settings, file downloads, offline rules       |
| `src/lib/api/`        | Contract types and the API client                                                                                                                                                     |
| `src/lib/state/`      | Reactive state: clock, resources, connectors, search, optimistic deadline changes, study timer, pomodoro, offline, course files                                                       |
| `src/lib/components/` | Components                                                                                                                                                                            |
| `src/routes/`         | `/login`, `/` (Ask), `/chat/[id]`, `/today`, `/week`, `/deadlines`, `/courses`, `/courses/[key]`, `/exams`, `/grades`, `/news`, `/planner`, `/mensa`, `/rooms`, `/timer`, `/settings` |
| `src/service-worker/` | The service worker (own `tsconfig.json`, no DOM); its logic is `src/lib/sw.ts`                                                                                                        |
| `static/`             | `manifest.webmanifest` and the app icons (drawn from `favicon.svg`)                                                                                                                   |
| `static/theme.js`     | Sets the theme before the first paint                                                                                                                                                 |

## Rules

- Times are always Europe/Vienna, 24 h. Use `src/lib/time.ts`, never `toLocaleString`.
- API strings are text, never `{@html}`; links from the API go through `ExternalLink.svelte`.
- `cancelled` only means "no longer in KUSSS", so the UI says "Cancelled or removed".
- `moodle_open: false` never means "submitted" for certain, so the UI does not claim it.
- The average and the study progress are always labelled unofficial (`UNOFFICIAL` in `grades.ts`).
- JKU Hub never registers for anything: `RegisterDialog.svelte` only opens KUSSS, after a confirmation.
- `registered: null` is "unknown", never "no".
- Course titles go through `CourseLink.svelte`, which only links a usable `course_key`.
- Nothing is loaded from other origins. The CSP in `vite.config.ts` enforces it.
- Start polling and timers in `onMount`, not `$effect`: an effect runs again for every state it reads.
- The planner is a local plan: it says "Local plan, nothing is sent to JKU", never suggests that it
  registers anything, and says that whether a course is offered in a term is not known.
  Prerequisites are shown as raw text with "Not checked by JKU Hub".
- The pomodoro runs only in the browser and does not start or stop study sessions; its sound is off
  until it is switched on.
- Settings (`/settings`, `g ,`): the calendar feed's link is a secret. It is built only from
  `window.location.origin` and a `/feed/<one segment>` path (`feedLink` in `settings.ts`), and a new
  link replaces the old one only after a confirmation. Everything that comes from JKU Hub's
  configuration (notifications, Moodle course content) is shown read-only, with how to change it.
  The ntfy target shows host and topic only (`ntfyTarget`), never a token.
- Moodle file downloads (course page, "Files", only for a course with a Moodle course): a download
  opens each file and folder in Moodle, which marks it as viewed. So `POST /api/courses/{key}/files`
  is sent only from the "Download" button of `DownloadDialog.svelte`, which says what Moodle records
  before anything is sent; Escape, Cancel and Close send nothing, and nothing is retried or started
  by itself. The job is polled every 2 s only while it runs and the page can be seen
  (`state/course-files.svelte.ts`, `files.ts`). File names, paths, problems and errors are text that
  shows every character (`visibleText`: control and bidi characters become "[U+202E]").

## Offline and installing

`src/lib/sw.ts` keeps the app shell per version and the answers of `GET /api/*` for offline
reading: network first, the kept copy only when JKU Hub cannot be reached, marked with
`X-JKU-Hub-Saved-At` so that the page says "Offline, data from …". `/api/session`, `/api/health`,
search answers, `/api/settings` (it holds the feed's secret link), `/api/feed/*`,
`/api/notifications/*`, `/api/chat/*`, `/api/files/*` and `/api/courses/{key}/files` are never kept
(checked on the path with its %-escapes decoded, as the backend routes it), and the service worker never touches the
calendar feed (`/feed/*`) at all, not even offline. All kept answers are deleted on logout (before
and after the request), on any 401 and when the login page opens; an answer still on its way during
a logout goes into the deleted cache. Nothing is queued or sent later: a change made offline fails with a message.
A new version takes over at once; open pages of the old one keep their files and offer "Reload",
nothing reloads by itself. Without a secure context (plain HTTP from another device) there is no
service worker and no Cache Storage, and the app works the same, only without offline reading.
