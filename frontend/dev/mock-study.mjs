// Development only: invented grades, exams, courses and news for mock-api.mjs.

const HOUR = 3_600_000;

/** "2030W" for a date key. */
export function termOf(key) {
  const year = Number(key.slice(0, 4));
  const month = Number(key.slice(5, 7));
  if (month >= 10) return `${year}W`;
  return month < 3 ? `${year - 1}W` : `${year}S`;
}

export function previousTerm(term) {
  const year = Number(term.slice(0, 4));
  return term.endsWith('W') ? `${year}S` : `${year - 1}W`;
}

/** [LVA number, title, type, ECTS, hours per week, lecturers, Moodle URL] */
const COURSES = [
  ['999.001', 'Erfundene Algorithmen', 'VO', 3, 2, ['Erika Muster'], '/course/view.php?id=1'],
  [
    '999.002',
    'Betriebssysteme zum Schein',
    'UE',
    4.5,
    3,
    ['Max Beispiel'],
    '/course/view.php?id=2',
  ],
  ['999.003', 'Lineare Beispielgebra', 'VO', 6, 4, ['Erika Muster', 'Dritte Person'], null],
  [
    '999.004',
    'Programmierübung <img src=x onerror=alert(1)>',
    'PR',
    3,
    1,
    ['<script>alert(1)</script>'],
    'javascript:alert(1)',
  ],
  ['999.005', 'Überlappungslehre', 'KV', null, null, [], null],
  ['999.006', 'Verschobene Vorlesung', 'VO', 3, 2, ['Erika Muster'], null],
  [
    '999.007',
    'Umgezogene Übung mit einem wirklich ausgesprochen langen Titel, der nicht in eine Zeile passt',
    'UE',
    1.5,
    1,
    ['Max Beispiel'],
    null,
  ],
];
const OLD_COURSES = [
  ['998.001', 'Einführung ins Erfinden', 'VL', 3, 2, ['Erika Muster'], '/course/view.php?id=8'],
  ['998.002', 'Logik der Attrappen', 'KV', 4.5, 3, ['Dritte Person'], null],
];

const MOODLE = 'https://moodle.example.org';

/** Courses that the timetable and the deadlines know, by LVA number. */
export const KNOWN_LVAS = new Set(COURSES.map(([lva]) => lva));

/** Everything here depends on the moment the mock was started or reset. */
export function createStudy({ iso, at, addDays, dayOf, mondayOf, now, room, event }) {
  let id = 5000;
  const nextId = () => (id += 1);
  const today = dayOf(now());
  const term = termOf(today);
  const lastTerm = previousTerm(term);
  const emptyTerm = previousTerm(lastTerm);
  const inHours = (hours) => iso(now() + hours * HOUR);
  const onDay = (days, time) => iso(at(addDays(today, days), time));

  // -- courses --------------------------------------------------------------------------------

  const toCourse =
    (courseTerm) =>
    ([lva_nr, title, course_type, ects, hours_per_week, lecturers, moodle]) => ({
      key: `${courseTerm}-${lva_nr}`,
      term: courseTerm,
      lva_nr,
      title,
      course_type,
      ects,
      hours_per_week,
      lecturers,
      moodle_url: moodle?.startsWith('/') ? MOODLE + moodle : moodle,
    });
  const courses = [...COURSES.map(toCourse(term)), ...OLD_COURSES.map(toCourse(lastTerm))];
  const keyOf = (lva) => courses.find((c) => c.lva_nr === lva)?.key ?? null;

  // A whole term of dates for the first course.
  const monday = mondayOf(today);
  const extraEvents = [];
  for (let week = -9; week <= 8; week += 1) {
    if (week === 0 || week === 1) continue; // in mock-api.mjs
    extraEvents.push(
      event(addDays(monday, 7 * week), '08:30', '10:00', 'Erfundene Algorithmen', 'HS 91'),
    );
  }

  const activity = (name, module, extra = {}) => ({
    id: nextId(),
    name,
    module,
    url: `${MOODLE}/mod/${module}/view.php?id=${id}`,
    first_seen_at: inHours(-200),
    is_new: false,
    ...extra,
  });
  const fresh = { is_new: true, first_seen_at: inHours(-5) };
  const sections = {
    [`${term}-999.001`]: [
      {
        title: 'Allgemeines',
        activities: [
          activity('Ankündigungen', 'forum'),
          activity('Skriptum (PDF, Stand November)', 'resource', fresh),
          activity('Aufzeichnungen', 'opencast'),
        ],
      },
      { title: 'Leerer Abschnitt', activities: [] },
      {
        title: null,
        activities: [
          activity('Übungsblatt <b>5</b>', 'assign', fresh),
          activity('Quiz 3', 'quiz'),
          activity('Aktivität ohne Link', 'label', { url: null }),
          activity('Aktivität mit kaputtem Link', 'url', { url: 'javascript:alert(1)' }),
          activity('Unbekanntes Modul', 'hvp'),
        ],
      },
      {
        title: 'Woche 12: ein Abschnitt mit einem wirklich ausgesprochen langen Namen',
        activities: [
          activity(
            'Folien_zur_Vorlesung_12_mit_einem_langen_Namen_ohne_Leerzeichen.pdf',
            'resource',
          ),
          activity('Diskussion', 'forum'),
        ],
      },
    ],
  };

  // -- grades ---------------------------------------------------------------------------------

  const grade = (days, title, text, short, value, ects, extra = {}) => ({
    id: nextId(),
    title,
    course_type: 'VL',
    lva_nr: '998.001',
    term: termOf(addDays(today, days)),
    course_key: null,
    grade: text,
    grade_short: short,
    numeric: value !== null,
    positive: value !== 5,
    counts_for_average: value !== null,
    ects,
    graded_on: addDays(today, days),
    recognised: false,
    module: 'Grundlagen',
    first_seen_at: inHours(days * 24),
    value,
    ...extra,
  });
  const grades = [
    grade(-6, 'Erfundene Algorithmen', 'Sehr gut', '1', 1, 3, {
      lva_nr: '999.001',
      course_key: keyOf('999.001'),
      course_type: 'VO',
    }),
    grade(-9, 'Programmierübung <img src=x onerror=alert(1)>', 'Gut', '2', 2, 3, {
      lva_nr: '999.004',
      course_key: keyOf('999.004'),
      course_type: 'PR',
      module: null,
    }),
    grade(-30, 'Seminar über nichts', 'Mit Erfolg teilgenommen', 'MET', null, 1.5, {
      course_type: 'SE',
      lva_nr: '997.010',
      module: 'Freie Studienleistungen',
    }),
    grade(-130, 'Einführung ins Erfinden', 'Befriedigend', '3', 3, 3, {
      course_key: `${lastTerm}-998.001`,
    }),
    grade(-140, 'Logik der Attrappen', 'Genügend', '4', 4, 4.5, {
      lva_nr: '998.002',
      course_key: `${lastTerm}-998.002`,
      course_type: 'KV',
    }),
    grade(-150, 'Statistik der Einzelfälle', 'Nicht genügend', '5', 5, 3, {
      lva_nr: '997.003',
      counts_for_average: false,
    }),
    grade(-330, 'Grundlagen des Ausgedachten', 'Sehr gut', '1', 1, 6, { lva_nr: '996.001' }),
    grade(-340, 'Mathematik für Figuren', 'Gut', '2', 2, 6, { lva_nr: '996.002' }),
    grade(
      -350,
      'Interdisziplinäre Lehrveranstaltung mit einem Titel, der für schmale Bildschirme viel zu lang ist',
      'Mit ausgezeichnetem Erfolg teilgenommen',
      null,
      null,
      3,
      { lva_nr: null, course_type: null, module: null, recognised: true },
    ),
    grade(-900, 'Anerkannte Leistung ohne Semester', 'Gut', '2', 2, 3, {
      term: null,
      lva_nr: null,
      course_type: null,
      recognised: true,
      counts_for_average: false,
      module: null,
    }),
  ];
  const gradeJson = (g) => {
    const json = { ...g };
    delete json.value;
    return json;
  };

  function averageOf(list) {
    const counted = list.filter((g) => g.counts_for_average);
    const ects = counted.reduce((sum, g) => sum + g.ects, 0);
    const weighted = counted.reduce((sum, g) => sum + g.ects * g.value, 0);
    return { value: ects ? weighted / ects : null, ects, count: counted.length };
  }

  const positive = grades.filter((g) => g.positive);
  const course = (title, ects, status, course_key = null, course_type = 'VL') => ({
    title,
    course_type,
    ects,
    status,
    course_key,
  });
  const progress = {
    programme: 'Erfundene Informatik',
    version: '2028W',
    ects_total: 180,
    ects_done: positive.reduce((sum, g) => sum + g.ects, 0),
    unmatched: positive.filter((g) => g.module === null).map(gradeJson),
    modules: [
      {
        name: 'Grundlagen',
        ects_required: 22.5,
        ects_done: 22.5,
        courses: [
          course('Grundlagen des Ausgedachten', 6, 'done'),
          course('Mathematik für Figuren', 6, 'done'),
          course('Einführung ins Erfinden', 3, 'done', `${lastTerm}-998.001`),
          course('Erfundene Algorithmen', 3, 'done', keyOf('999.001'), 'VO'),
        ],
      },
      {
        name: 'Systeme und Attrappen <b>fett</b>',
        ects_required: 24,
        ects_done: 4.5,
        courses: [
          course('Logik der Attrappen', 4.5, 'done', `${lastTerm}-998.002`, 'KV'),
          course('Betriebssysteme zum Schein', 4.5, 'current', keyOf('999.002'), 'UE'),
          course('Verteilte Einbildung', 6, 'open', null, null),
          course('Seltsamer Zustand', 3, 'paused', null),
        ],
      },
      {
        name: 'Ein Modul mit einem ausgesprochen langen Namen und noch keiner Leistung',
        ects_required: 90,
        ects_done: 0,
        courses: [],
      },
      {
        name: 'Freie Studienleistungen',
        ects_required: 9,
        ects_done: 12,
        courses: [course('Seminar über nichts', 1.5, 'done', null, 'SE')],
      },
    ],
    steop: { state: 'COMPLETED', done: 12, required: 12 },
  };

  // -- exams ----------------------------------------------------------------------------------

  const exam = (days, from, to, title, extra = {}) => ({
    id: nextId(),
    title,
    lva_nr: '999.001',
    term,
    course_key: keyOf('999.001'),
    course_type: 'VO',
    start: onDay(days, from),
    end: to === null ? null : onDay(days, to),
    location: 'HS 91',
    room: room('HS 91'),
    mode: 'written',
    registered: false,
    registration_state: null,
    registration_begin: inHours(-400),
    registration_end: inHours(24 * (days - 3)),
    unregister_deadline: inHours(24 * (days - 2)),
    registrations: 34,
    max_registrations: 120,
    status: 'scheduled',
    change: null,
    ...extra,
  });
  const exams = [
    // Like the backend, the list still contains what ended a few hours ago.
    exam(0, '07:00', '08:00', 'Frühprüfung von heute', { lva_nr: null, course_key: null }),
    exam(3, '09:00', '11:00', 'Überlappungslehre', {
      lva_nr: '999.005',
      course_key: keyOf('999.005'),
      course_type: 'KV',
      registration_end: inHours(20),
      registrations: 40,
      max_registrations: 40,
    }),
    exam(9, '08:30', '10:00', 'Erfundene Algorithmen', {
      registered: true,
      registration_state: 'SIGNON',
      registrations: 84,
    }),
    exam(12, '13:45', '15:15', 'Betriebssysteme zum Schein', {
      lva_nr: '999.002',
      course_key: keyOf('999.002'),
      registered: null,
      registration_state: 'WAITING_LIST_B',
      location: 'K 999A',
      room: room('K 999A'),
    }),
    exam(15, '12:00', null, 'Lineare Beispielgebra', {
      lva_nr: '999.003',
      course_key: keyOf('999.003'),
      registered: null,
      registration_begin: inHours(50),
      location: null,
      room: null,
      mode: null,
      unregister_deadline: null,
      registrations: null,
    }),
    exam(18, '10:15', '11:45', 'Abgesagtes Seminar', {
      lva_nr: '999.008',
      course_key: null,
      status: 'cancelled',
    }),
    exam(20, '17:15', '18:45', 'Verschobene Vorlesung', {
      lva_nr: '999.006',
      course_key: keyOf('999.006'),
      status: 'moved',
      registered: true,
      registration_state: 'SIGNON',
      unregister_deadline: null,
      max_registrations: null,
      change: {
        id: nextId(),
        kind: 'moved',
        item_type: 'exam',
        item_id: 1,
        title: 'Verschobene Vorlesung',
        detected_at: inHours(-30),
        old: { start: onDay(19, '15:30'), end: onDay(19, '17:00'), location: 'HS 91' },
        new: { start: onDay(20, '17:15'), end: onDay(20, '18:45'), location: 'HS 91' },
      },
    }),
    exam(
      40,
      '08:00',
      '12:00',
      'Prüfung <script>alert(1)</script> mit einem Titel, der fast nichts verrät und trotzdem lang ist',
      {
        lva_nr: null,
        course_key: null,
        course_type: null,
        term: null,
        mode: null,
        location: 'X9 100',
        room: room('X9 100'),
        registered: null,
        registration_state: '<img src=x onerror=alert(1)>',
        registration_begin: null,
        registration_end: null,
        unregister_deadline: null,
        registrations: null,
        max_registrations: null,
      },
    ),
  ];
  const pastExams = [
    exam(-20, '09:00', '11:00', 'Erfundene Algorithmen', {
      registered: true,
      registration_state: 'SIGNON',
    }),
    exam(-160, '09:00', '11:00', 'Logik der Attrappen', {
      lva_nr: '998.002',
      course_key: `${lastTerm}-998.002`,
      term: lastTerm,
    }),
  ];
  const termDates = [
    {
      term,
      kind: 'courses',
      label: 'Lehrveranstaltungszeit',
      start: addDays(today, -55),
      end: addDays(today, 60),
    },
    {
      term,
      kind: 'registration',
      label: 'Anmeldefrist <i>Prüfungen</i>',
      start: onDay(5, '00:00'),
      end: onDay(30, '23:59'),
    },
    {
      term: 'Sonderfrist',
      kind: 'other',
      label: 'Frist eines unbekannten Semesters',
      start: addDays(today, 90),
      end: addDays(today, 91),
    },
  ];

  // -- news -----------------------------------------------------------------------------------

  const NEWS = [
    ['added', 'grade', 'Erfundene Algorithmen', '999.001', null],
    ['moved', 'event', 'Verschobene Vorlesung', '999.006', null],
    ['added', 'activity', 'Skriptum (PDF, Stand November)', '999.001', `${MOODLE}/mod/1`],
    ['room_changed', 'event', 'Umgezogene Übung', '999.007', null],
    ['updated', 'exam', 'Betriebssysteme zum Schein', '999.002', null],
    ['removed', 'event', 'Abgesagtes Seminar', null, null],
    ['added', 'deadline', 'Übungsblatt <b>5</b>', '999.001', `${MOODLE}/mod/2`],
    ['moved', 'exam', 'Verschobene Vorlesung', '999.006', null],
    ['updated', 'activity', 'Ein ganz normaler Eintrag', null, 'javascript:alert(1)'],
    ['moved', 'deadline', 'Projektabgabe Teil 1', '999.002', null],
    ['removed', 'exam', 'Prüfung <script>alert(1)</script>', null, null],
    ['restored', 'event', 'Lineare Beispielgebra', '999.003', null],
    ['updated', 'grade', 'Logik der Attrappen', null, null],
    ['added', 'exam', 'Überlappungslehre', '999.005', null],
    ['removed', 'activity', 'Alte Folien', '999.002', null],
    ['renamed', 'forum', 'Eine Art, die diese Seite nicht kennt', null, null],
  ];
  const news = [];
  for (let i = 129; i >= 0; i -= 1) {
    const [kind, item_type, title, lva, url] = NEWS[i % NEWS.length];
    const hours = 2 + i * 3.7;
    const values = (shift) => ({
      start: inHours(shift),
      end: inHours(shift + 1.5),
      location: 'HS 91',
    });
    let before = null;
    let after = null;
    if (kind === 'moved' && item_type === 'deadline') {
      before = { due: inHours(100) };
      after = { due: inHours(124) };
    } else if (kind === 'moved') {
      before = values(40);
      after = values(64);
    } else if (kind === 'room_changed') {
      before = { location: 'HS 91' };
      after = { location: 'X9 100' };
    }
    news.unshift({
      id: nextId(),
      kind,
      item_type,
      item_id: i + 1,
      title,
      detected_at: inHours(-hours),
      old: before,
      new: after,
      course_key: lva ? keyOf(lva) : null,
      url,
    });
  }

  return {
    term,
    terms: [term, lastTerm, emptyTerm],
    courses,
    extraEvents,
    sections,
    grades,
    gradeJson,
    averageOf,
    progress,
    exams,
    pastExams,
    termDates,
    news,
  };
}

/** Case-insensitive, like the backend. At most 50 hits. */
export function search(query, { study, events, deadlines }) {
  const needle = query.trim().toLocaleLowerCase('de-AT');
  if (needle.length < 2) return [];
  const hit = (kind, item, title, subtitle, extra = {}) => ({
    kind,
    id: item.id ?? 0,
    title,
    subtitle,
    course_key: item.course_key ?? null,
    url: null,
    ...extra,
  });
  const all = [
    ...study.grades.map((g) => hit('grade', g, g.title, `${g.grade} · ${g.term ?? ''}`)),
    ...study.courses.map((c) =>
      hit('course', c, c.title, `${c.course_type} · LVA ${c.lva_nr} · ${c.term}`, {
        course_key: c.key,
      }),
    ),
    ...events.map((e) => hit('event', e, e.title, `${e.start.slice(0, 16).replace('T', ', ')}`)),
    ...deadlines.map((d) =>
      hit('deadline', d, d.title, `Due ${d.due.slice(0, 16).replace('T', ', ')}`, { url: d.url }),
    ),
    ...study.exams.map((e) => hit('exam', e, e.title, e.start.slice(0, 10))),
    ...Object.entries(study.sections).flatMap(([course_key, list]) =>
      list.flatMap((s) =>
        s.activities.map((a) =>
          hit('activity', { ...a, course_key }, a.name, a.module, { url: a.url }),
        ),
      ),
    ),
    {
      kind: 'forum',
      id: 1,
      title: 'Treffer einer unbekannten Art',
      subtitle: 'führt nirgendwo hin',
      course_key: null,
      url: null,
    },
  ];
  return all
    .filter((h) => `${h.title} ${h.subtitle}`.toLocaleLowerCase('de-AT').includes(needle))
    .slice(0, 50);
}
