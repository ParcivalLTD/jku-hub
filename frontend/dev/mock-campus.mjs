// Development only: invented Mensa menus, rooms, curriculum plan and study sessions for
// mock-api.mjs. Everything here is made up.

import { previousTerm, termOf } from './mock-study.mjs';

const MIN = 60_000;
const HOUR = 60 * MIN;
const DAY = 24 * HOUR;

export class Failure extends Error {
  constructor(status, detail) {
    super(detail);
    this.status = status;
  }
}

function nextTerm(term) {
  const year = Number(term.slice(0, 4));
  return term.endsWith('W') ? `${year + 1}S` : `${year}W`;
}

/** Oldest first. */
const termOrder = (a, b) =>
  Number(a.slice(0, 4)) * 2 +
  (a.endsWith('W') ? 1 : 0) -
  (Number(b.slice(0, 4)) * 2 + (b.endsWith('W') ? 1 : 0));

// -- Mensa ------------------------------------------------------------------------------------

const dish = (name, price, extra = {}) => ({
  name,
  sides: null,
  prices: price === null ? [] : [{ label: null, price }],
  allergens: [],
  category: null,
  ...extra,
});

const RESTAURANTS = [
  {
    name: 'Mensa am Erfundenen Platz',
    closed_reason: null,
    groups: [
      {
        name: 'Menü Klassisch',
        dishes: [
          dish('Erdäpfelgulasch', 5.4, {
            sides: 'Gebäck, kleiner Salat',
            allergens: ['A', 'G', 'L'],
            category: 'vegetarisch',
          }),
          dish('Schnitzel vom Probierschwein', 7.9, { allergens: ['A', 'C', 'G'] }),
        ],
      },
      {
        name: 'Tagesteller <b>fett</b>',
        dishes: [
          dish('Pasta <img src=x onerror=alert(1)>', null, {
            prices: [
              { label: 'Studierende', price: 4.9 },
              { label: 'Bedienstete', price: 6.1 },
            ],
            sides: '<script>alert(1)</script>',
            category: 'vegan',
          }),
        ],
      },
      { name: 'Leere Gruppe', dishes: [] },
    ],
  },
  {
    name: 'Café Beispiel',
    closed_reason: 'Heute wegen Inventur geschlossen',
    groups: [],
  },
  { name: 'Bistro ohne Plan', closed_reason: null, groups: [] },
  {
    name: 'Restaurant mit einem wirklich ausgesprochen langen Namen, der umbrechen muss',
    closed_reason: null,
    groups: [
      {
        name: '',
        dishes: [
          dish('Frittatensuppe', 2.2, { allergens: ['A', 'C', 'L'] }),
          dish('Kaspressknödel', 3.1),
          dish('Linsen-Dal mit einem Namen ohne Leerzeichen_ganz_lang_und_noch_länger', 5.9, {
            category: 'vegan',
          }),
          dish('Topfenstrudel', 2.8, { allergens: ['A', 'C', 'G'] }),
          dish('Preis kaputt', Number.NaN),
        ],
      },
    ],
  },
];

export function mensa(flags, now, iso) {
  if (flags.failMensa) throw new Failure(500, 'the menu could not be read');
  if (flags.empty || flags.unsynced) {
    return { restaurants: [], as_of: flags.unsynced ? null : iso(now() - 2 * HOUR) };
  }
  const asOf = iso(now() - (flags.oldMenu ? 2 * DAY : 2 * HOUR));
  if (flags.noMenu) {
    // Nothing published anywhere, and nothing closed either.
    return {
      restaurants: RESTAURANTS.map((r) => ({ ...r, closed_reason: null, groups: [] })),
      as_of: asOf,
    };
  }
  return { restaurants: RESTAURANTS, as_of: asOf };
}

// -- rooms ------------------------------------------------------------------------------------

const MAP = 'https://example.org/map/';

const BUILDINGS = [
  { prefix: 'K', name: 'Keplergebäude', map_url: `${MAP}k` },
  { prefix: 'S3', name: 'Science Attrappe 3', map_url: `${MAP}s3` },
  { prefix: 'X9', name: 'Beispielgebäude <b>X</b>', map_url: 'javascript:alert(1)' },
  { prefix: 'TW', name: 'Teichwerk ohne Karte', map_url: null },
  { prefix: 'ÖH', name: 'Haus der Österreichischen Übungen', map_url: `${MAP}oeh` },
];

const HALLS = [
  ...Array.from({ length: 12 }, (_, i) => ({
    name: `HS ${i + 1}`,
    code: `K ${String(i + 1).padStart(3, '0')}A`,
    building_name: 'Keplergebäude',
    map_url: `${MAP}k`,
  })),
  { name: 'HS 18', code: 'S3 048', building_name: 'Science Attrappe 3', map_url: `${MAP}s3` },
  { name: 'HS <img src=x onerror=alert(1)>', code: null, building_name: null, map_url: null },
  {
    name: 'Hörsaal Ödland',
    code: 'ÖH 001',
    building_name: 'Haus der Österreichischen Übungen',
    map_url: 'javascript:alert(1)',
  },
];

export function rooms(flags) {
  if (flags.failRooms) throw new Failure(500, 'the room list is broken');
  if (flags.empty) return { halls: [], buildings: [] };
  return { halls: HALLS, buildings: BUILDINGS };
}

export function lookupRoom(flags, q) {
  if (flags.failLookup) throw new Failure(500, 'the lookup is broken');
  const text = (q ?? '').trim().toUpperCase().replace(/\s+/g, ' ');
  if (text.length > 60) throw new Failure(422, 'query too long');
  const hall = HALLS.find((h) => h.name.toUpperCase() === text && h.code);
  if (hall) {
    const prefix = hall.code.split(' ')[0];
    return {
      raw: text,
      code: hall.code,
      building_prefix: prefix,
      building_name: hall.building_name,
      map_url: hall.map_url,
      alias: hall.name,
    };
  }
  const match = /^([A-ZÖ]+\d?) ?(\d{3}[A-Z]?)$/.exec(text);
  const building = match && BUILDINGS.find((b) => b.prefix === match[1]);
  if (!building) return null;
  const code = `${building.prefix} ${match[2]}`;
  return {
    raw: code,
    code,
    building_prefix: building.prefix,
    building_name: building.name,
    map_url: building.map_url,
    alias: HALLS.find((h) => h.code === code)?.name ?? null,
  };
}

// -- planner ----------------------------------------------------------------------------------

/** [title, type, ECTS, status, Studienhandbuch page or null, LVA number of a known course] */
const CURRICULUM = [
  {
    name: 'Grundlagen',
    ects_required: 22.5,
    courses: [
      ['Grundlagen des Ausgedachten', 'VL', 6, 'done', 101],
      ['Mathematik für Figuren', 'VL', 6, 'done', 102],
      ['Einführung ins Erfinden', 'VL', 3, 'done', 103],
      ['Erfundene Algorithmen', 'VO', 3, 'done', 104, '999.001'],
    ],
  },
  {
    name: 'Systeme und Attrappen <b>fett</b>',
    ects_required: 30,
    courses: [
      ['Logik der Attrappen', 'KV', 4.5, 'done', 201],
      ['Betriebssysteme zum Schein', 'UE', 4.5, 'current', 202, '999.002'],
      ['Verteilte Einbildung', 'VL', 6, 'open', 203],
      ['Netze aus Luft', 'VL', 3, 'open', 204],
      ['Seltsamer Zustand', 'VL', 3, 'paused', null],
      ['Programmierung <img src=x onerror=alert(1)>', 'PR', 3, 'open', 205],
      ['Kurs ohne Typ', null, 1.5, 'open', 207],
    ],
  },
  {
    name: 'Wahlfächer',
    ects_required: 12,
    courses: [
      // The same course as in the module above: planned once, like the backend does it.
      ['Verteilte Einbildung', 'VL', 6, 'open', 203],
      ['Kurs ohne Seite', 'SE', 3, 'open', null],
      [
        'Seminar mit einem wirklich ausgesprochen langen Titel, der auf schmalen Bildschirmen umbrechen muss',
        'SE',
        3,
        'open',
        206,
      ],
    ],
  },
  {
    name: 'Ein Modul mit einem ausgesprochen langen Namen und noch keiner Lehrveranstaltung',
    ects_required: 90,
    courses: [],
  },
];

const PAGES = new Set(
  CURRICULUM.flatMap((m) => m.courses.map((c) => c[4])).filter((p) => p !== null),
);

export function createCampus({ now, iso, dayOf, addDays, at, courseKeyOf, knownKeys }) {
  const current = termOf(dayOf(now()));
  const terms = [current];
  while (terms.length < 8) terms.push(nextTerm(terms.at(-1)));

  let planId = 100;
  const items = new Map();
  const addItem = (title, course_type, term) => {
    planId += 1;
    items.set(planId, { id: planId, title, course_type, term });
  };
  addItem('Netze aus Luft', 'VL', terms[1]);
  addItem('Verteilte Einbildung', 'VL', terms[2]);
  addItem('Programmierung <img src=x onerror=alert(1)>', 'PR', previousTerm(current));

  const findItem = (title, type) =>
    [...items.values()].find((i) => i.title === title && i.course_type === type) ?? null;

  function planner(flags) {
    if (flags.failPlanner) throw new Failure(500, 'the curriculum could not be read');
    if (flags.noCurriculum || flags.empty || flags.unsynced) {
      return {
        programme: null,
        version: null,
        current_term: current,
        terms,
        modules: [],
        by_term: terms.map((term) => ({ term, ects: 0 })),
      };
    }
    const byTerm = new Map(terms.map((t) => [t, 0]));
    const counted = new Set();
    const modules = CURRICULUM.map((module) => {
      let done = 0;
      let planned = 0;
      const courses = module.courses.map(([title, course_type, ects, status, page_id, lva]) => {
        if (status === 'done') done += ects;
        let item = status === 'open' ? findItem(title, course_type) : null;
        if (item && counted.has(item.id)) item = null;
        if (item) {
          counted.add(item.id);
          planned += ects;
          byTerm.set(item.term, (byTerm.get(item.term) ?? 0) + ects);
        }
        return {
          title,
          course_type,
          ects,
          page_id,
          status,
          course_key: lva ? courseKeyOf(lva) : null,
          planned_term: item ? item.term : null,
          plan_id: item ? item.id : null,
        };
      });
      return {
        name: module.name,
        ects_required: module.ects_required,
        ects_done: done,
        ects_planned: planned,
        courses,
      };
    });
    return {
      programme: 'Erfundene Informatik',
      version: '2028W',
      current_term: current,
      terms,
      modules,
      by_term: [...byTerm]
        .sort(([a], [b]) => termOrder(a, b))
        .map(([term, ects]) => ({ term, ects })),
    };
  }

  function writable(flags) {
    if (flags.failPlan) throw new Failure(500, 'could not write to the database');
  }

  function plan(flags, body) {
    writable(flags);
    if (!terms.includes(body.term)) throw new Failure(422, 'that term cannot be planned');
    const found = CURRICULUM.flatMap((m) => m.courses).filter(
      ([title, type]) => title === body.title && type === (body.course_type ?? null),
    );
    if (found.length === 0) throw new Failure(404, 'not a course of your curriculum');
    if (found.every((c) => c[3] !== 'open'))
      throw new Failure(409, 'that course is already done or running');
    if (findItem(body.title, body.course_type ?? null))
      throw new Failure(409, 'that course is already planned');
    addItem(body.title, body.course_type ?? null, body.term);
    return [201, { id: planId }];
  }

  function move(flags, id, body) {
    writable(flags);
    if (!terms.includes(body.term)) throw new Failure(422, 'that term cannot be planned');
    const item = items.get(id);
    if (!item) throw new Failure(404, 'no such plan entry');
    item.term = body.term;
    return null;
  }

  function unplan(flags, id) {
    writable(flags);
    if (!items.delete(id)) throw new Failure(404, 'no such plan entry');
    return null;
  }

  function courseInfo(flags, pageId) {
    if (!PAGES.has(pageId)) throw new Failure(404, 'not a page of your curriculum');
    if (flags.failInfo) throw new Failure(503, 'Studienhandbuch: HTTP 502');
    const course = CURRICULUM.flatMap((m) => m.courses).find((c) => c[4] === pageId);
    const [title, type] = course;
    const hostile = pageId === 205;
    return {
      page_id: pageId,
      title: `${title}${type ? ` ${type}` : ''}`,
      code: `${String(pageId).padStart(3, '0')}ERFI${type ?? ''}`,
      url: hostile ? 'javascript:alert(1)' : `https://example.org/studienhandbuch/${pageId}`,
      fields: [
        {
          label: 'Ziele',
          text: 'Die Studierenden können Dinge erfinden.\nUnd sie danach erklären.',
        },
        {
          label: 'Lehrinhalte',
          text: hostile
            ? '<img src=x onerror=alert(1)> <b>fett</b>'
            : 'Erfinden, Prüfen, Verwerfen.',
        },
        { label: 'Beurteilungskriterien', text: 'Schriftliche Prüfung' },
        { label: 'Sprache', text: 'Deutsch' },
      ],
      prerequisites:
        pageId === 206
          ? null
          : hostile
            ? '<script>alert(1)</script>'
            : 'Positive Absolvierung von „Grundlagen des Ausgedachten“ und\n„Mathematik für Figuren“.',
      fetched_at: iso(now() - 3 * DAY),
    };
  }

  // -- study timer ----------------------------------------------------------------------------

  let sessionId = 500;
  const sessions = [];
  const session = (daysAgo, from, minutes, course_key, note = null) => {
    sessionId += 1;
    const start = at(addDays(dayOf(now()), -daysAgo), from);
    sessions.push({
      id: sessionId,
      course_key,
      note,
      started: start,
      ended: start + minutes * MIN + (minutes === 0 ? 30_000 : 0),
    });
  };
  const algo = courseKeyOf('999.001');
  const os = courseKeyOf('999.002');
  const xss = courseKeyOf('999.004');
  session(0, '08:00', 50, algo, 'Übungsblatt 5 <b>vorbereitet</b>');
  session(0, '09:10', 0, null, 'Nur kurz');
  session(1, '14:00', 95, os);
  session(2, '10:00', 40, xss, '<img src=x onerror=alert(1)>');
  session(3, '16:30', 120, algo);
  session(
    5,
    '09:00',
    25,
    null,
    'Ohne Kurs, mit einer Notiz, die ziemlich lang ist und auf schmalen Bildschirmen umbrechen muss',
  );
  session(12, '11:00', 60, os);
  session(40, '11:00', 60, os);
  let running = null;

  const titleOf = (key) => (key ? courseTitleOf(key) : null);
  let courseTitleOf = () => null;

  function minutesOf(s) {
    const end = s.ended ?? now();
    return Math.max(0, Math.floor((end - s.started) / MIN));
  }

  const sessionJson = (s) => ({
    id: s.id,
    course_key: s.course_key,
    course_title: titleOf(s.course_key),
    note: s.note,
    started_at: iso(s.started),
    ended_at: s.ended === null ? null : iso(s.ended),
    minutes: minutesOf(s),
  });

  function timer(flags) {
    if (flags.failTimer) throw new Failure(500, 'the database is locked');
    const today = dayOf(now());
    const days = Array.from({ length: 7 }, (_, i) => addDays(today, i - 6));
    const all = flags.empty ? [] : [...sessions, ...(running ? [running] : [])];
    const recent = all
      .filter((s) => s.started >= now() - 31 * DAY)
      .sort((a, b) => b.started - a.started || b.id - a.id);
    const perDay = new Map();
    const perCourse = new Map();
    for (const s of recent) {
      const day = dayOf(s.started);
      perDay.set(day, (perDay.get(day) ?? 0) + minutesOf(s));
      if (s.started >= now() - 30 * DAY)
        perCourse.set(s.course_key, (perCourse.get(s.course_key) ?? 0) + minutesOf(s));
    }
    return {
      running: running ? sessionJson(running) : null,
      today_minutes: perDay.get(today) ?? 0,
      week: days.map((date) => ({ date, minutes: perDay.get(date) ?? 0 })),
      by_course: [...perCourse]
        .sort((a, b) => b[1] - a[1])
        .map(([course_key, minutes]) => ({ course_key, title: titleOf(course_key), minutes })),
      sessions: recent.slice(0, 50).map(sessionJson),
    };
  }

  function startTimer(flags, body) {
    if (flags.failTimerAction) throw new Failure(500, 'could not write to the database');
    const key = body.course_key ?? null;
    if (key !== null && !knownKeys().has(key)) throw new Failure(404, 'no such course');
    if (running) throw new Failure(409, 'a study session is already running');
    sessionId += 1;
    const note = typeof body.note === 'string' && body.note.trim() ? body.note.trim() : null;
    running = { id: sessionId, course_key: key, note, started: now(), ended: null };
    return [201, sessionJson(running)];
  }

  function stopTimer(flags) {
    if (flags.failTimerAction) throw new Failure(500, 'could not write to the database');
    if (!running) throw new Failure(409, 'no study session is running');
    running.ended = Math.min(now(), running.started + 12 * HOUR);
    sessions.push(running);
    const stopped = running;
    running = null;
    return sessionJson(stopped);
  }

  function deleteSession(flags, id) {
    if (flags.failTimerAction) throw new Failure(500, 'could not write to the database');
    const index = sessions.findIndex((s) => s.id === id);
    if (index === -1) {
      if (running?.id === id) {
        running = null;
        return null;
      }
      throw new Failure(404, 'no such study session');
    }
    sessions.splice(index, 1);
    return null;
  }

  /** For the switches: a session that has been running for a while. */
  function runFor(minutes, courseKey = algo) {
    sessionId += 1;
    running = {
      id: sessionId,
      course_key: courseKey,
      note: 'Läuft schon <b>eine Weile</b>',
      started: now() - minutes * MIN,
      ended: null,
    };
  }

  return {
    planner,
    plan,
    move,
    unplan,
    courseInfo,
    timer,
    startTimer,
    stopTimer,
    deleteSession,
    runFor,
    setTitles(fn) {
      courseTitleOf = fn;
    },
  };
}
