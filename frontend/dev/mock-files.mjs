// Development only: invented Moodle file downloads for mock-api.mjs (docs/api.md, "Moodle file
// downloads"). Everything here is made up: nothing is opened, downloaded or written anywhere.
//
// Without a switch, three courses of this term have a Moodle course: Erfundene Algorithmen
// (40 files, one no longer on disk, long names, Unicode, a bidi trick), Betriebssysteme zum Schein
// (nothing downloaded yet) and the course with HTML in its title (a Linux path, HTML in names).
// Einführung ins Erfinden (last term) has two Moodle courses; all other courses have none.
// "Download" starts a job that moves on by one Moodle activity with every GET of its course.
//
// Switches (POST /__mock), for whichever course is opened next:
//   {"files": "none"}      no course has a Moodle course
//   {"files": "empty"}     nothing downloaded yet anywhere
//   {"files": "running"}   a download of this course runs and moves on with every GET, then ends
//   {"files": "done"} {"files": "stopped"} {"files": "failed"}   how the last download ended
//                          ("failed" with the error "JKU login needed")
//   {"files": "problems"}  the last download ended with many problems, some with HTML in them
//   {"files": "busy"}      a download for another course runs (it moves on only on its own page)
//   {"files": null}        back to the data above
//   {"failFiles": true}    GET fails with 500
//   {"failDownload": 409}  POST fails with this status (400, 404, 409 or 500)
//   {"failStop": 500}      POST /api/files/stop fails with this status

import { Failure } from './mock-campus.mjs';

const DAY = 86_400_000;

/** Shown wherever text from the backend appears, to prove it stays text. */
const XSS = '<img src=x onerror=alert(1)><script>alert(2)</script>';

/** What a download opens: [activity name, files it holds]; null: a folder shown inline. */
const ACTIVITIES = [
  ['Skriptum (PDF, Stand Dezember)', ['Skriptum (Stand Dezember).pdf']],
  ['Übungsblatt 13', ['Übungen/Blatt 13.pdf']],
  ['Folien Woche 13 – Graphen', ['Folien/Folie 13 – Graphen.pdf']],
  ['Übungsmaterial', null],
  [`Beispielcode ${XSS}`, [`Beispielcode/main <b>fett</b>.py`]],
  ['Literaturliste 📚', ['Literaturliste 📚.txt']],
  ['Lösungen (Ordner)', ['Lösungen/Lösung 1.pdf', 'Lösungen/Lösung 2.pdf']],
  ['Folien Woche 12', ['Folien/Folie 12.pdf']],
];

const sortByPath = (files) =>
  files.sort((a, b) => (a.path < b.path ? -1 : a.path > b.path ? 1 : 0));

export function createFiles({ now, iso, study }) {
  const term = study.term;
  const lastTerm = study.courses.find((c) => c.lva_nr === '998.001')?.term ?? term;
  const keys = {
    algo: `${term}-999.001`,
    os: `${term}-999.002`,
    xss: `${term}-999.004`,
    old: `${lastTerm}-998.001`,
  };

  const ago = (days) => iso(now() - days * DAY);
  const file = (path, activity, size, days, extra = {}) => ({
    path,
    activity,
    size,
    downloaded_at: ago(days),
    on_disk: true,
    ...extra,
  });

  function algoFiles() {
    const list = [
      file('Skriptum (Stand Oktober).pdf', 'Skriptum (PDF, Stand Oktober)', 3_400_000, 40),
      file('Organisatorisches.pdf', 'Organisatorisches', 245_000, 60),
      file('Leere Datei.txt', 'Leere Datei', 0, 30),
      file('Kurz.txt', 'Kurz', 512, 30),
      file('Aufzeichnung Vorlesung 1.mp4', 'Aufzeichnungen', 120_000_000, 50),
      file('Virtuelle Maschine.ova', 'Virtuelle Maschine', 2_500_000_000, 45),
      file('Alte Folien/Folie 00 (gelöscht).pdf', 'Alte Folien', 1_234_567, 400, {
        on_disk: false,
      }),
      file(
        'Folien_zur_Vorlesung_12_mit_einem_wirklich_ausgesprochen_langen_Namen_ohne_Leerzeichen_der_nicht_in_eine_Zeile_passt.pdf',
        'Folien_zur_Vorlesung_12_mit_einem_langen_Namen_ohne_Leerzeichen.pdf',
        4_800_000,
        3,
      ),
      file('Unicode/Lösungen – Ärger mit Öl & Süßem (ß, ä, ö, ü).pdf', 'Lösungen', 98_000, 5),
      file('Unicode/数学讲义 第1章.pdf', 'Unicode', 1_500_000, 5),
      file('Unicode/Σημειώσεις.pdf', 'Unicode', 77_000, 5),
      file('Unicode/Конспект лекций.docx', 'Unicode', 33_000, 5),
      file('Unicode/مرحبا بالعالم.txt', 'Unicode', 1_100, 5),
      file('Unicode/📚 Literatur.txt', 'Unicode', 2_000, 5),
      file(`${XSS}.pdf`, `<b>Fett</b> ${XSS}`, 1_000, 2),
      file('Rechnung\u202efdp.exe', 'Bidi-Trick', 2_048, 1),
    ];
    for (let n = 1; n <= 12; n += 1) {
      const nn = String(n).padStart(2, '0');
      list.push(
        file(`Übungen/Blatt ${nn}.pdf`, `Übungsblatt ${n}`, 180_000 + n * 1_000, 90 - n * 7),
      );
      list.push(
        file(`Folien/Folie ${nn}.pdf`, `Folien Woche ${n}`, 2_000_000 + n * 50_000, 92 - n * 7),
      );
    }
    return sortByPath(list);
  }

  function initial(preset) {
    if (preset === 'none') return new Map();
    const empty = preset === 'empty';
    const folder = (t, name) => `C:\\Users\\Mock\\Uni\\${t}\\${name}`;
    return new Map([
      [
        keys.algo,
        [
          {
            moodle_course_id: 101,
            name: `Erfundene Algorithmen (${term})`,
            folder: folder(term, 'Erfundene Algorithmen'),
            files: empty ? [] : algoFiles(),
          },
        ],
      ],
      [
        keys.os,
        [
          {
            moodle_course_id: 102,
            name: 'Betriebssysteme zum Schein',
            folder: folder(term, 'Betriebssysteme zum Schein'),
            files: [],
          },
        ],
      ],
      [
        keys.xss,
        [
          {
            moodle_course_id: 104,
            name: `Programmierübung ${XSS}`,
            folder: `/home/mock/Uni/${term}/Programmierübung ${XSS}`,
            files: empty
              ? []
              : sortByPath([
                  file(`Abgabe/${XSS}.zip`, `Abgabe ${XSS}`, 12_345, 1),
                  file('Angabe "Teil 1" & \'Teil 2\'.pdf', 'Angabe', 56_789, 2),
                  file('javascript:alert(1).pdf', 'javascript:alert(1)', 4_000, 3),
                ]),
          },
        ],
      ],
      [
        keys.old,
        [
          {
            moodle_course_id: 108,
            name: 'Einführung ins Erfinden (VL)',
            folder: folder(lastTerm, 'Einführung ins Erfinden (VL)'),
            files: empty ? [] : [file('Skriptum.pdf', 'Skriptum', 2_100_000, 200)],
          },
          {
            moodle_course_id: 109,
            name: 'Einführung ins Erfinden – Übung',
            folder: folder(lastTerm, 'Einführung ins Erfinden – Übung'),
            files: empty
              ? []
              : [
                  file('Blatt 1.pdf', 'Übungsblatt 1', 150_000, 210),
                  file('Blatt 2.pdf', 'Übungsblatt 2', 160_000, 203, { on_disk: false }),
                ],
          },
        ],
      ],
    ]);
  }

  let preset = null;
  let moodle = initial(null);
  /** The latest job of each course. */
  let jobs = new Map();
  /** The one download that runs, if any: { key, job, step, again, stop }. */
  let running = null;
  /** Courses whose preset job has been made. */
  let prepared = new Set();
  let nextJob = 1;

  const PROBLEMS = [
    'Folder “Übungsmaterial” is shown inline on the course page; its files were not fetched',
    `Resource “${XSS}” could not be saved: the file name is not allowed on this computer`,
    'Resource “Aufzeichnung Vorlesung 2” is larger than 2 GB and was skipped',
    'Folder “Lösungen” answered 403 forbidden',
    'Resource “Übungsblatt 7” has no file',
    `Resource “${'Ein_sehr_langer_Name_'.repeat(6)}” timed out after 60 s`,
    'Resource “Skriptum” is a link to another website and was not followed',
    'Folder “Alte Klausuren” is hidden from students',
    'Resource “数学讲义” answered 404 not found',
    'Resource “Kurz.txt” changed on this computer; the new version was saved as “Kurz (2).txt”',
    'Resource “Opencast” is not a file',
    'Resource “Leere Datei” is empty',
  ];

  function job(key, fields = {}) {
    return {
      id: nextJob++,
      course_key: key,
      state: 'running',
      started_at: iso(now() - 3 * 60_000),
      finished_at: null,
      opened: 0,
      downloaded: 0,
      unchanged: 0,
      current: null,
      problems: [],
      error: null,
      ...fields,
    };
  }

  const ended = (fields) => ({ finished_at: iso(now() - 60_000), current: null, ...fields });

  function run(key, again, step = 0, fields = {}) {
    const started = job(key, { current: ACTIVITIES[step]?.[0] ?? null, ...fields });
    jobs.set(key, started);
    running = { key, job: started, step, again, stop: false };
    return started;
  }

  /** The job of a switch, made the first time its course is asked for. */
  function prepare(key) {
    if (prepared.has(key) || !moodle.has(key)) return;
    prepared.add(key);
    if (preset === 'running' && running === null) {
      run(key, false, 2, { opened: 2, downloaded: 1, unchanged: 1 });
    } else if (preset === 'done') {
      jobs.set(key, job(key, ended({ state: 'done', opened: 9, downloaded: 5, unchanged: 3 })));
    } else if (preset === 'stopped') {
      jobs.set(key, job(key, ended({ state: 'stopped', opened: 3, downloaded: 2, unchanged: 1 })));
    } else if (preset === 'failed') {
      jobs.set(
        key,
        job(
          key,
          ended({
            state: 'failed',
            opened: 1,
            error: 'JKU login needed',
            problems: [PROBLEMS[0]],
          }),
        ),
      );
    } else if (preset === 'problems') {
      jobs.set(
        key,
        job(
          key,
          ended({ state: 'done', opened: 14, downloaded: 4, unchanged: 2, problems: PROBLEMS }),
        ),
      );
    } else if (preset === 'busy' && running === null) {
      const other = key === keys.algo ? keys.os : keys.algo;
      run(other, false, 1, { opened: 1, downloaded: 1 });
      prepared.add(other);
    }
  }

  /** Moves the running download on by one activity: called for every GET of its course. */
  function advance() {
    const r = running;
    const j = { ...r.job };
    if (r.stop) {
      Object.assign(j, { state: 'stopped', finished_at: iso(now()), current: null });
    } else {
      const activity = ACTIVITIES[r.step];
      if (activity) {
        const [name, paths] = activity;
        const course = moodle.get(r.key)[0];
        j.opened += 1;
        if (paths === null) {
          j.problems = [
            ...j.problems,
            `Folder “${name}” is shown inline on the course page; its files were not fetched`,
          ];
        }
        for (const path of paths ?? []) {
          const known = course.files.find((f) => f.path === path);
          if (known && known.on_disk) {
            j.unchanged += 1;
          } else {
            course.files = sortByPath([
              ...course.files.filter((f) => f.path !== path),
              file(path, name, 100_000 + path.length * 3_000, 0),
            ]);
            j.downloaded += 1;
          }
        }
      }
      r.step += 1;
      // Without "again", what was downloaded before is not opened at all.
      while (!r.again && ACTIVITIES[r.step]?.[1]?.every((p) => hasFile(r.key, p))) r.step += 1;
      const next = ACTIVITIES[r.step];
      if (next) j.current = next[0];
      else Object.assign(j, { state: 'done', finished_at: iso(now()), current: null });
    }
    r.job = j;
    jobs.set(r.key, j);
    if (j.state !== 'running') running = null;
  }

  const hasFile = (key, path) =>
    moodle.get(key)?.[0]?.files.some((f) => f.path === path && f.on_disk);

  return {
    setFlags(flags) {
      if (!('files' in flags) && !flags.reset) return;
      preset = flags.files ?? null;
      moodle = initial(preset);
      jobs = new Map();
      running = null;
      prepared = new Set();
    },

    get(flags, key) {
      if (flags.failFiles) throw new Failure(500, 'the database is locked');
      if (!study.courses.some((c) => c.key === key)) throw new Failure(404, 'no such course');
      prepare(key);
      if (running?.key === key) advance();
      return {
        courses: moodle.get(key) ?? [],
        job: jobs.get(key) ?? null,
        busy_with: running && running.key !== key ? running.key : null,
      };
    },

    start(flags, key, body) {
      const status = Number(flags.failDownload ?? 0);
      if (status === 400 || body.confirm !== true) throw new Failure(400, 'confirm must be true');
      if (status === 404 || !moodle.has(key)) {
        throw new Failure(404, 'no Moodle course for this course');
      }
      if (status === 409 || running) throw new Failure(409, 'a download is already running');
      if (status) throw new Failure(status, `could not start ${XSS}`);
      const again = body.again === true;
      let step = 0;
      while (!again && ACTIVITIES[step]?.[1]?.every((p) => hasFile(key, p))) step += 1;
      const started = run(key, again, step, { started_at: iso(now()) });
      return [202, { job: started }];
    },

    stop(flags) {
      if (flags.failStop)
        throw new Failure(Number(flags.failStop), 'the download could not be stopped');
      if (running) running.stop = true;
      return null;
    },
  };
}
