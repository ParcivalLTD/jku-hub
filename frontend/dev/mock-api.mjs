// Development only: a stand-in for the backend (docs/api.md) with invented data.
// The application never imports this file.
//
//   node dev/mock-api.mjs                  API on http://127.0.0.1:8399, password "mock"
//   node dev/mock-api.mjs --serve build    also serves the built app, like FastAPI does
//   MOCK_NOW=2026-12-01T10:40:00+01:00     starts the mock's clock at this moment
//   MOCK_PORT=8400                         another port
//
// POST /__mock with a JSON object switches failures and states on and off, e.g.
//   {"failPatch": true} {"failToday": true} {"failVisit": true} {"failConnectors": true}
//   {"failGrades": true} {"failProgress": true} {"failExams": true} {"failPast": true}
//   {"failCourses": true} {"failCourse": true} {"failNews": true} {"failOlder": true}
//   {"failSearch": true} {"unsynced": true} {"noCurriculum": true} {"searchLatency": 800}
//   {"empty": true} {"passwordSet": false} {"authRequired": true} {"latency": 1500} {"reset": true}
// Milestone 3 (data in mock-campus.mjs):
//   {"failMensa": true} {"noMenu": true} {"oldMenu": true} {"failRooms": true} {"failLookup": true}
//   {"failPlanner": true} {"failPlan": true} {"failInfo": true} {"failTimer": true}
//   {"failTimerAction": true} {"timerRunning": true} {"longSession": true}
// Milestone 3, part 2 (settings, calendar feed, ntfy; the switches are listed in
// mock-settings.mjs), e.g. {"feedOff": true} {"notify": "refused"}
//   GET /feed/<secret>.ics answers without a login, like the real calendar feed.
// Moodle file downloads (data and switches in mock-files.mjs), e.g. {"files": "running"}
//   {"files": "failed"} {"files": "busy"} {"files": "none"} {"failDownload": 409}
// Chat with Claude (canned answers and switches in mock-chat.mjs), e.g. {"chat": "no-key"}
//   {"chat": "busy"} {"chat": "stream-error"} {"chat": "refusal"} {"chat": "cut-off"}
//   {"chat": "malformed"} {"chat": "slow"} {"chat": null}
//   {"down": true}   every request except /__mock is cut off, like a backend that is not running
//   {"serve": "<folder>"}   with --serve: serve another build from now on (a new version)

import { createServer } from 'node:http';
import { readFile } from 'node:fs/promises';
import path from 'node:path';
import { createCampus, Failure, lookupRoom, mensa, rooms } from './mock-campus.mjs';
import { createChat, STREAMED } from './mock-chat.mjs';
import { createFiles } from './mock-files.mjs';
import { createSettings } from './mock-settings.mjs';
import { createStudy, KNOWN_LVAS, search, termOf } from './mock-study.mjs';

const PORT = Number(process.env.MOCK_PORT ?? 8399);
const PASSWORD = 'mock';
const serveIndex = process.argv.indexOf('--serve');
let staticDir = serveIndex === -1 ? null : path.resolve(process.argv[serveIndex + 1] ?? 'build');

const MIN = 60_000;
const HOUR = 60 * MIN;
const DAY = 24 * HOUR;

const clockOffset = process.env.MOCK_NOW ? Date.parse(process.env.MOCK_NOW) - Date.now() : 0;
const now = () => Date.now() + clockOffset;

// -- Europe/Vienna ----------------------------------------------------------------------------

const viennaFormat = new Intl.DateTimeFormat('sv-SE', {
  timeZone: 'Europe/Vienna',
  dateStyle: 'short',
  timeStyle: 'medium',
});

/** ISO 8601 with Vienna's offset, as the backend sends it. */
function iso(ms) {
  const wall = viennaFormat.format(ms).replace(' ', 'T');
  const offset = Math.round((Date.parse(`${wall}Z`) - Math.floor(ms / 1000) * 1000) / MIN);
  const sign = offset < 0 ? '-' : '+';
  const pad = (n) => String(n).padStart(2, '0');
  return `${wall}${sign}${pad(Math.floor(Math.abs(offset) / 60))}:${pad(Math.abs(offset) % 60)}`;
}

const dayOf = (ms) => iso(ms).slice(0, 10);
const addDays = (key, n) =>
  new Date(Date.parse(`${key}T00:00Z`) + n * DAY).toISOString().slice(0, 10);

/** The moment of a Vienna wall-clock time. */
function at(key, time) {
  const guess = Date.parse(`${key}T${time}:00Z`);
  for (const offset of [1, 2]) {
    const ms = guess - offset * HOUR;
    if (iso(ms).startsWith(`${key}T${time}`)) return ms;
  }
  return guess;
}

function mondayOf(key) {
  const weekday = (new Date(`${key}T00:00Z`).getUTCDay() + 6) % 7;
  return addDays(key, -weekday);
}

// -- invented data ----------------------------------------------------------------------------

const ROOMS = {
  'HS 91': ['HS 91', null, null, null, null],
  'K 999A': ['K 999A', 'K', 'Keplergebäude', 'https://example.org/map/k', null],
  'X9 100': ['X9 100', 'X9', 'Beispielgebäude', 'https://example.org/map/x9', 'Großer Testraum'],
  'ZZ 5': ['ZZ 5', 'ZZ', 'Haus mit kaputtem Link', 'javascript:alert(1)', null],
};

function room(raw) {
  const known = ROOMS[raw];
  if (!raw) return null;
  const [code, building_prefix, building_name, map_url, alias] = known ?? [
    null,
    null,
    null,
    null,
    null,
  ];
  return { raw, code, building_prefix, building_name, map_url, alias };
}

let nextId = 1;

const courseKey = (lva) => (KNOWN_LVAS.has(lva) ? `${termOf(dayOf(now()))}-${lva}` : null);

function event(day, from, to, title, location, extra = {}) {
  const result = {
    id: nextId++,
    kind: 'course',
    title,
    lva_nr: '999.001',
    course_type: 'VO',
    lecturer: 'Erika Muster',
    start: iso(at(day, from)),
    end: iso(at(day, to)),
    location,
    room: room(location),
    status: 'scheduled',
    change: null,
    source: 'kusss-ical',
    ...extra,
  };
  return { ...result, course_key: courseKey(result.lva_nr) };
}

function change(item, kind, before, after, hoursAgo = 3) {
  return {
    id: nextId++,
    kind,
    item_type: 'event',
    item_id: item.id,
    title: item.title,
    detected_at: iso(now() - hoursAgo * HOUR),
    old: before,
    new: after,
  };
}

const values = (e) => ({ start: e.start, end: e.end, location: e.location });

function deadline(hours, title, extra = {}) {
  const result = {
    id: nextId++,
    title,
    module: 'assign',
    course_name: 'Erfundene Algorithmen',
    lva_nrs: ['999.001'],
    due: iso(now() + hours * HOUR),
    url: 'https://moodle.example.org/mod/assign/view.php?id=1',
    done: false,
    hidden: false,
    moodle_open: true,
    first_seen_at: iso(now() - 4 * DAY),
    source: 'moodle-ajax',
    ...extra,
  };
  return { ...result, course_key: courseKey(result.lva_nrs[0]) };
}

let state;

function reset() {
  nextId = 1;
  const today = dayOf(now());
  const monday = mondayOf(today);
  const day = (n) => addDays(monday, n);
  const events = [
    event(day(0), '08:30', '10:00', 'Erfundene Algorithmen', 'HS 91'),
    event(day(0), '13:45', '15:15', 'Betriebssysteme zum Schein', 'K 999A', {
      course_type: 'UE',
      lva_nr: '999.002',
    }),
    event(day(1), '08:30', '10:00', 'Lineare Beispielgebra', 'K 999A', { lva_nr: '999.003' }),
    event(day(1), '10:15', '11:45', 'Erfundene Algorithmen', 'X9 100', { course_type: 'UE' }),
    event(day(1), '10:30', '12:00', 'Programmierübung <img src=x onerror=alert(1)>', 'HS 91', {
      course_type: 'PR',
      lva_nr: '999.004',
    }),
    event(day(1), '11:45', '13:15', 'Überlappungslehre', 'ZZ 5', {
      course_type: 'KV',
      lva_nr: '999.005',
    }),
    event(day(1), '15:30', '17:00', 'Betriebssysteme zum Schein', 'K 999A', { lva_nr: '999.002' }),
    event(day(2), '12:00', '13:30', 'Verschobene Vorlesung', 'HS 91', { lva_nr: '999.006' }),
    event(day(2), '15:00', '15:00', 'Eintrag ohne Dauer', null, {
      kind: 'other',
      course_type: null,
      lva_nr: null,
      lecturer: null,
    }),
    event(day(3), '10:15', '11:45', 'Umgezogene Übung', 'X9 100', {
      course_type: 'UE',
      lva_nr: '999.007',
    }),
    event(day(3), '13:45', '16:15', 'Abgesagtes Seminar', 'K 999A', {
      course_type: 'SE',
      lva_nr: '999.008',
    }),
    event(day(4), '09:00', '11:00', 'Erfundene Algorithmen', 'HS 91', {
      kind: 'exam',
      course_type: 'VL',
    }),
    event(
      day(4),
      '12:00',
      '13:30',
      'Neu angelegtes Tutorium mit einem wirklich ausgesprochen langen Titel',
      'Online',
      {
        course_type: 'UE',
        lva_nr: '999.009',
        lecturer: 'Max Beispiel, Erika Muster, Dritte Person',
      },
    ),
    event(day(7), '08:30', '10:00', 'Erfundene Algorithmen', 'HS 91'),
    event(day(8), '00:00', '00:00', 'Ganztägiger Aktionstag', null, {
      kind: 'other',
      course_type: null,
      lva_nr: null,
      lecturer: null,
      end: iso(at(day(9), '00:00')),
    }),
  ];
  const find = (title) => events.find((e) => e.title === title);

  const moved = find('Verschobene Vorlesung');
  moved.status = 'moved';
  moved.change = change(
    moved,
    'moved',
    { ...values(moved), start: iso(at(day(1), '17:15')), end: iso(at(day(1), '18:45')) },
    values(moved),
  );
  const roomChanged = find('Umgezogene Übung');
  roomChanged.status = 'room_changed';
  roomChanged.change = change(
    roomChanged,
    'room_changed',
    { location: 'HS 91' },
    { location: 'X9 100' },
    26,
  );
  const cancelled = find('Abgesagtes Seminar');
  cancelled.status = 'cancelled';
  cancelled.change = change(cancelled, 'removed', values(cancelled), null, 5);
  const added = events.find((e) => e.title.startsWith('Neu angelegtes'));
  added.status = 'new';
  added.change = change(added, 'added', null, values(added), 30);

  const deadlines = [
    deadline(-20, 'Übungsblatt 4'),
    deadline(3.5, 'Übungsblatt <b>5</b>'),
    deadline(9, 'Checkmark Einheit 6', {
      module: 'checkmark',
      course_name: 'Betriebssysteme zum Schein',
      lva_nrs: ['999.002', '999.012'],
    }),
    deadline(31, 'Quiz 3', {
      module: 'quiz',
      moodle_open: false,
      course_name: 'Lineare Beispielgebra',
      lva_nrs: ['999.003'],
    }),
    deadline(60, 'Reflexion im Forum', {
      module: 'forum',
      moodle_open: null,
      url: null,
      course_name: null,
      lva_nrs: [],
      first_seen_at: iso(now() - HOUR),
    }),
    deadline(130, 'Projektabgabe Teil 1', {
      course_name: 'Betriebssysteme zum Schein',
      lva_nrs: ['999.002'],
    }),
    deadline(400, 'Peer-Review', { module: 'workshop', url: 'javascript:alert(1)' }),
    deadline(500, 'Lektion 2 (schon erledigt)', { module: 'lesson', done: true }),
    deadline(520, 'Ausgeblendeter Eintrag', { module: 'other', hidden: true }),
    deadline(-70, 'Alter Kalendereintrag', { module: 'other', moodle_open: null }),
  ];

  const study = createStudy({ iso, at, addDays, dayOf, mondayOf, now, room, event });
  const campus = createCampus({
    now,
    iso,
    dayOf,
    addDays,
    at,
    courseKeyOf: (lva) =>
      study.courses.find((c) => c.lva_nr === lva && c.term === study.term)?.key ?? null,
    knownKeys: () => new Set(study.courses.map((c) => c.key)),
  });
  campus.setTitles((key) => study.courses.find((c) => c.key === key)?.title ?? null);
  state = {
    campus,
    settings: createSettings({ now, iso }),
    files: createFiles({ now, iso, study }),
    chat: createChat({ now, iso }),
    events: [...events, ...study.extraEvents],
    deadlines,
    study,
    lastVisit: now() - 2 * DAY,
    sessions: new Set(),
    wrong: 0,
    flags: {},
    connectors: [
      {
        name: 'kusss-ical',
        label: 'KUSSS timetable (iCal)',
        health: 'ok',
        success: now() - 20 * MIN,
        error: null,
        errorAt: null,
      },
      {
        name: 'moodle-ajax',
        label: 'Moodle deadlines',
        health: 'degraded',
        success: now() - 3 * HOUR,
        error: 'two courses could not be read',
        errorAt: now() - HOUR,
      },
      {
        name: 'moodle-ical',
        label: 'Moodle calendar (iCal)',
        health: 'never_run',
        success: null,
        error: null,
        errorAt: null,
      },
    ],
    running: new Map(),
  };
}

const deadlineJson = (d) => ({
  ...d,
  overdue: Date.parse(d.due) < now() && d.moodle_open === true && !d.done,
});

// -- routes -----------------------------------------------------------------------------------

function eventsOn(day) {
  if (state.flags.empty) return [];
  const from = at(day, '00:00');
  const to = at(addDays(day, 1), '00:00');
  return state.events
    .filter((e) => {
      const start = Date.parse(e.start);
      return start < to && (Date.parse(e.end) > from || start >= from);
    })
    .sort((a, b) => Date.parse(a.start) - Date.parse(b.start));
}

function today() {
  if (state.flags.failToday) throw new Failure(500, 'the database is locked');
  const t = now();
  const upcoming = state.events
    .filter((e) => Date.parse(e.start) > t && e.status !== 'cancelled')
    .sort((a, b) => Date.parse(a.start) - Date.parse(b.start));
  const next = state.flags.empty ? null : (upcoming[0] ?? null);
  const open = state.flags.empty ? [] : state.deadlines;
  const fresh = (stamp) => state.lastVisit !== null && Date.parse(stamp) > state.lastVisit;
  return {
    now: iso(t),
    next_event: next,
    minutes_until_next: next ? Math.floor((Date.parse(next.start) - t) / MIN) : null,
    today: eventsOn(dayOf(t)),
    deadlines_72h: open
      .filter((d) => {
        const due = Date.parse(d.due);
        return due >= t && due <= t + 72 * HOUR && !d.done && !d.hidden && d.moodle_open !== false;
      })
      .map(deadlineJson),
    new_since_last_visit: {
      changes: state.flags.empty
        ? []
        : state.events.flatMap((e) => (e.change && fresh(e.change.detected_at) ? [e.change] : [])),
      deadlines: open.filter((d) => fresh(d.first_seen_at)).map(deadlineJson),
    },
    last_visit_at: state.lastVisit === null ? null : iso(state.lastVisit),
  };
}

function week(start) {
  if (state.flags.failWeek) throw new Failure(500, 'the database is locked');
  const monday = mondayOf(start ?? dayOf(now()));
  const days = Array.from({ length: 7 }, (_, i) => {
    const date = addDays(monday, i);
    return { date, events: eventsOn(date) };
  });
  const changes = new Map(
    days.flatMap((d) => d.events).flatMap((e) => (e.change ? [[e.change.id, e.change]] : [])),
  );
  return { week_start: monday, days, changes: [...changes.values()] };
}

function deadlines(query) {
  if (state.flags.failDeadlines) throw new Failure(503, 'still starting up');
  if (state.flags.empty) return [];
  const done = query.get('include_done') === 'true';
  const hidden = query.get('include_hidden') === 'true';
  return state.deadlines
    .filter((d) => (done || !d.done) && (hidden || !d.hidden))
    .filter((d) => done || Date.parse(d.due) >= now() || d.moodle_open === true)
    .sort((a, b) => Date.parse(a.due) - Date.parse(b.due))
    .map(deadlineJson);
}

function patchDeadline(id, body) {
  if (state.flags.failPatch) throw new Failure(500, 'could not write to the database');
  const found = state.deadlines.find((d) => d.id === id);
  if (!found) throw new Failure(404, 'no such deadline');
  if (typeof body.done === 'boolean') found.done = body.done;
  if (typeof body.hidden === 'boolean') found.hidden = body.hidden;
  return deadlineJson(found);
}

// -- milestone 2 ------------------------------------------------------------------------------

const asOf = () => (state.flags.unsynced ? null : iso(now() - 35 * MIN));
/** Nothing to show: either there is nothing, or nothing has been synced yet. */
const nothing = () => state.flags.empty || state.flags.unsynced;

function grades() {
  if (state.flags.failGrades) throw new Failure(500, 'the database is locked');
  const { study } = state;
  const list = nothing() ? [] : study.grades;
  const terms = [...new Set(list.map((g) => g.term))].filter((t) => t !== null);
  return {
    grades: list.map(study.gradeJson),
    average: study.averageOf(list),
    average_by_term: terms.map((term) => ({
      term,
      average: study.averageOf(list.filter((g) => g.term === term)),
    })),
    as_of: asOf(),
  };
}

function progress() {
  if (state.flags.failProgress) throw new Failure(503, 'the curriculum is being read');
  const { study } = state;
  if (nothing()) {
    return {
      programme: null,
      version: null,
      ects_total: null,
      ects_done: 0,
      unmatched: [],
      modules: [],
      steop: null,
      as_of: asOf(),
    };
  }
  const full = { ...study.progress, as_of: asOf() };
  return state.flags.noCurriculum ? { ...full, ects_total: null, modules: [], steop: null } : full;
}

function exams(past) {
  if (state.flags.failExams || (past && state.flags.failPast)) {
    throw new Failure(500, 'the database is locked');
  }
  const { study } = state;
  if (nothing()) return { exams: [], term_dates: [], as_of: asOf() };
  return {
    exams: past ? [...study.pastExams, ...study.exams] : study.exams,
    term_dates: study.termDates,
    as_of: asOf(),
  };
}

function courseSummary(course) {
  const upcoming = state.events
    .filter((e) => e.course_key === course.key && e.status !== 'cancelled')
    .filter((e) => Date.parse(e.start) > now())
    .sort((a, b) => Date.parse(a.start) - Date.parse(b.start));
  const summary = { ...course };
  delete summary.hours_per_week;
  return {
    ...summary,
    next_event: upcoming[0] ?? null,
    open_deadlines: state.deadlines.filter(
      (d) => d.course_key === course.key && !d.done && !d.hidden && d.moodle_open,
    ).length,
    grade: state.study.grades.find((g) => g.course_key === course.key)?.grade ?? null,
  };
}

function courses(term) {
  if (state.flags.failCourses) throw new Failure(500, 'the database is locked');
  const { study } = state;
  if (nothing()) return { terms: [], term: null, courses: [] };
  if (term !== null && !/^\d{4}[WS]$/.test(term)) throw new Failure(422, 'not a term');
  const chosen = term ?? study.term;
  return {
    terms: study.terms,
    term: chosen,
    courses: study.courses.filter((c) => c.term === chosen).map(courseSummary),
  };
}

function course(key) {
  if (state.flags.failCourse) throw new Failure(500, 'the database is locked');
  const { study } = state;
  const found = study.courses.find((c) => c.key === key);
  if (!found) throw new Failure(404, 'no such course');
  const bare = state.flags.empty || key.endsWith('999.005');
  const own = (item) => !bare && item.course_key === key;
  return {
    ...courseSummary(found),
    ...(bare ? { next_event: null, open_deadlines: 0, grade: null } : {}),
    hours_per_week: found.hours_per_week,
    events: state.events.filter(own),
    exams: [...study.pastExams, ...study.exams].filter(own),
    deadlines: state.deadlines.filter(own).map(deadlineJson),
    grades: study.grades.filter(own).map(study.gradeJson),
    sections: bare ? [] : (study.sections[key] ?? []),
    content_as_of: bare ? null : asOf(),
  };
}

function news(query) {
  if (state.flags.failNews) throw new Failure(500, 'the database is locked');
  const before = query.get('before') === null ? Infinity : Number(query.get('before'));
  if (before !== Infinity && state.flags.failOlder) throw new Failure(500, 'the disk is full');
  const limit = Number(query.get('limit') ?? 50);
  const older = nothing() ? [] : state.study.news.filter((c) => c.id < before);
  const changes = older.slice(0, limit);
  return {
    changes,
    next_before: older.length > limit ? changes.at(-1).id : null,
    last_visit_at: state.lastVisit === null ? null : iso(state.lastVisit),
  };
}

function find(query) {
  if (state.flags.failSearch) throw new Failure(500, 'the search index is broken');
  return nothing() ? [] : search(query, state);
}

// -- connectors -------------------------------------------------------------------------------

function connectors() {
  if (state.flags.failConnectors) throw new Failure(500, 'the database is locked');
  for (const [name, until] of state.running) {
    if (now() < until) continue;
    state.running.delete(name);
    const c = state.connectors.find((x) => x.name === name);
    c.success = now();
    if (c.health !== 'auth_required')
      Object.assign(c, { health: 'ok', error: null, errorAt: null });
  }
  return state.connectors.map((c) => ({
    name: c.name,
    label: c.label,
    health: c.health,
    last_success_at: c.success === null ? null : iso(c.success),
    last_error: c.error,
    last_error_at: c.errorAt === null ? null : iso(c.errorAt),
    next_run_at: iso(now() + 40 * MIN),
    running: state.running.has(c.name),
  }));
}

function sync({ connector }) {
  const names = connector ? [connector] : state.connectors.map((c) => c.name);
  if (names.some((n) => !state.connectors.some((c) => c.name === n))) {
    throw new Failure(404, 'no such connector');
  }
  for (const name of names) state.running.set(name, now() + 4000);
  return { started: names };
}

function relogin() {
  const expired = state.connectors.filter((c) => c.health === 'auth_required');
  setTimeout(() => {
    for (const c of expired)
      Object.assign(c, { health: 'ok', error: null, errorAt: null, success: now() });
  }, 5000);
  return { status: 'started' };
}

function setFlags(flags) {
  if (flags.reset) {
    const { sessions } = state;
    reset();
    state.sessions = sessions;
  }
  if (flags.authRequired) {
    const c = state.connectors.find((x) => x.name === 'moodle-ajax');
    Object.assign(c, {
      health: 'auth_required',
      error: 'the Moodle session has expired',
      errorAt: now() - 10 * MIN,
    });
  }
  if (flags.firstVisit) state.lastVisit = null;
  if (typeof flags.serve === 'string' && staticDir) staticDir = path.resolve(flags.serve);
  if (flags.timerRunning) state.campus.runFor(25);
  if (flags.longSession) state.campus.runFor(13 * 60);
  state.settings.setFlags(flags);
  state.files.setFlags(flags);
  state.chat.setFlags(flags);
  Object.assign(state.flags, flags);
  return state.flags;
}

function route(method, url, body, request, response) {
  const { pathname, searchParams } = url;
  if (pathname === '/__mock' && method === 'POST') return setFlags(body);

  const cookie = /(?:^|;\s*)jkuhub_session=([^;]+)/.exec(request.headers.cookie ?? '')?.[1];
  const authenticated = cookie !== undefined && state.sessions.has(cookie);

  if (pathname === '/api/health') return { status: 'ok', version: 'mock' };
  if (pathname === '/api/session') {
    if (state.flags.failSession) throw new Failure(500, 'the key store is not available');
    return { authenticated, password_set: state.flags.passwordSet !== false };
  }
  if (method === 'POST' && pathname === '/api/login') {
    if (state.wrong >= 5) throw new Failure(429, 'too many attempts, try again in a few minutes');
    if (body.password !== PASSWORD) {
      state.wrong += 1;
      throw new Failure(401, 'wrong password');
    }
    state.wrong = 0;
    const session = crypto.randomUUID();
    state.sessions.add(session);
    response.setHeader(
      'Set-Cookie',
      `jkuhub_session=${session}; HttpOnly; SameSite=Strict; Path=/`,
    );
    return null;
  }
  if (!authenticated) throw new Failure(401, 'not authenticated');

  if (method === 'GET') {
    if (pathname === '/api/today') return today();
    if (pathname === '/api/week') return week(searchParams.get('start'));
    if (pathname === '/api/deadlines') return deadlines(searchParams);
    if (pathname === '/api/connectors') return connectors();
    if (pathname === '/api/grades') return grades();
    if (pathname === '/api/progress') return progress();
    if (pathname === '/api/exams') return exams(searchParams.get('past') === 'true');
    if (pathname === '/api/courses') return courses(searchParams.get('term'));
    const filesOf = /^\/api\/courses\/([^/]+)\/files$/.exec(pathname)?.[1];
    if (filesOf) return state.files.get(state.flags, decodeURIComponent(filesOf));
    const key = /^\/api\/courses\/([^/]+)$/.exec(pathname)?.[1];
    if (key) return course(decodeURIComponent(key));
    if (pathname === '/api/news') return news(searchParams);
    if (pathname === '/api/search') return find(searchParams.get('q') ?? '');
    if (pathname === '/api/mensa') return mensa(state.flags, now, iso);
    if (pathname === '/api/rooms') return rooms(state.flags);
    if (pathname === '/api/rooms/lookup') return lookupRoom(state.flags, searchParams.get('q'));
    if (pathname === '/api/planner') return state.campus.planner(state.flags);
    const page = /^\/api\/planner\/courses\/(\d+)$/.exec(pathname)?.[1];
    if (page) return state.campus.courseInfo(state.flags, Number(page));
    if (pathname === '/api/timer') return state.campus.timer(state.flags);
    if (pathname === '/api/settings') return state.settings.settings(state.flags);
    if (pathname === '/api/chat') return state.chat.status(state.flags);
    if (pathname === '/api/chat/threads') return state.chat.threads();
  }
  if (method === 'POST') {
    if (pathname === '/api/logout') {
      state.sessions.delete(cookie);
      return null;
    }
    if (pathname === '/api/visit') {
      if (state.flags.failVisit) throw new Failure(500, 'could not write to the database');
      state.lastVisit = now();
      return null;
    }
    if (pathname === '/api/sync') return [202, sync(body)];
    if (pathname === '/api/auth/relogin') return [202, relogin()];
    if (pathname === '/api/planner/items') return state.campus.plan(state.flags, body);
    if (pathname === '/api/timer/start') return state.campus.startTimer(state.flags, body);
    if (pathname === '/api/timer/stop') return state.campus.stopTimer(state.flags);
    if (pathname === '/api/feed/rotate') return state.settings.rotate(state.flags);
    if (pathname === '/api/feed/disable') return state.settings.disable(state.flags);
    if (pathname === '/api/notifications/test') return state.settings.test(state.flags);
    const download = /^\/api\/courses\/([^/]+)\/files$/.exec(pathname)?.[1];
    if (download) return state.files.start(state.flags, decodeURIComponent(download), body);
    if (pathname === '/api/files/stop') return state.files.stop(state.flags);
    if (pathname === '/api/chat/ask') return state.chat.ask(state.flags, body, response);
  }
  const thread = /^\/api\/chat\/threads\/(\d+)$/.exec(pathname)?.[1];
  if (method === 'GET' && thread) return state.chat.thread(Number(thread));
  if (method === 'DELETE' && thread) return state.chat.remove(Number(thread));
  const item = /^\/api\/planner\/items\/(\d+)$/.exec(pathname)?.[1];
  if (method === 'PATCH' && item) return state.campus.move(state.flags, Number(item), body);
  if (method === 'DELETE' && item) return state.campus.unplan(state.flags, Number(item));
  const studied = /^\/api\/timer\/sessions\/(\d+)$/.exec(pathname)?.[1];
  if (method === 'DELETE' && studied) {
    return state.campus.deleteSession(state.flags, Number(studied));
  }
  const patch = /^\/api\/deadlines\/(\d+)$/.exec(pathname);
  if (method === 'PATCH' && patch) return patchDeadline(Number(patch[1]), body);
  throw new Failure(404, 'no such endpoint');
}

const TYPES = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript',
  '.css': 'text/css',
  '.svg': 'image/svg+xml',
  '.json': 'application/json',
  '.webmanifest': 'application/manifest+json',
  '.png': 'image/png',
  '.txt': 'text/plain; charset=utf-8',
};

async function serveStatic(pathname, response) {
  const index = path.join(staticDir, 'index.html');
  let file = path.join(staticDir, path.normalize(pathname));
  if (!file.startsWith(staticDir + path.sep) || !path.extname(file)) file = index;
  let content;
  try {
    content = await readFile(file);
  } catch {
    file = index;
    content = await readFile(index);
  }
  response.setHeader('Content-Type', TYPES[path.extname(file)] ?? 'application/octet-stream');
  response.end(content);
}

async function readBody(request) {
  let text = '';
  for await (const chunk of request) text += chunk;
  return text;
}

function send(response, status, value) {
  response.statusCode = status;
  if (value === undefined) return response.end();
  response.setHeader('Content-Type', 'application/json');
  return response.end(JSON.stringify(value));
}

reset();

createServer((request, response) => {
  void (async () => {
    const url = new URL(request.url ?? '/', 'http://mock');
    const method = request.method ?? 'GET';
    response.setHeader('Date', new Date(now()).toUTCString());
    if (state.flags.down && url.pathname !== '/__mock') {
      // Like a backend that is not running: no answer at all.
      request.socket.destroy();
      return;
    }
    try {
      if (url.pathname.startsWith('/feed/') && method === 'GET') {
        // The calendar feed: no login, since calendar apps cannot log in.
        const calendar = state.settings.feed(url.pathname, state.events);
        response.setHeader('Cache-Control', 'no-store');
        response.statusCode = calendar === null ? 404 : 200;
        response.setHeader('Content-Type', calendar === null ? 'text/plain' : 'text/calendar');
        return response.end(calendar ?? 'not found');
      }
      const isApi = url.pathname.startsWith('/api') || url.pathname === '/__mock';
      if (!isApi) {
        if (staticDir) return await serveStatic(url.pathname, response);
        throw new Failure(404, 'this mock only serves /api (see --serve)');
      }
      const text = await readBody(request);
      if (
        method !== 'GET' &&
        !(request.headers['content-type'] ?? '').startsWith('application/json')
      ) {
        throw new Failure(415, 'application/json required');
      }
      const origin = request.headers.origin;
      if (method !== 'GET' && origin && new URL(origin).host !== request.headers.host) {
        throw new Failure(403, 'cross-origin request refused');
      }
      const latency = Number(
        (url.pathname === '/api/search' ? state.flags.searchLatency : 0) ||
          state.flags.latency ||
          0,
      );
      if (latency > 0 && url.pathname !== '/__mock')
        await new Promise((r) => setTimeout(r, latency));
      const result = await route(method, url, text ? JSON.parse(text) : {}, request, response);
      if (result === STREAMED) return;
      if (result === null) return send(response, 204);
      if (Array.isArray(result) && typeof result[0] === 'number') {
        return send(response, result[0], result[1]);
      }
      return send(response, 200, result);
    } catch (error) {
      if (error instanceof Failure) return send(response, error.status, { detail: error.message });
      console.error(error);
      return send(response, 500, { detail: 'mock error' });
    }
  })();
}).listen(PORT, '127.0.0.1', () => {
  console.log(`Mock API on http://127.0.0.1:${PORT} (password: ${PASSWORD})`);
});
