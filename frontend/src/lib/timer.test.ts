import { describe, expect, it } from 'vitest';
import {
  clampMinutes,
  courseBars,
  dayBars,
  elapsedMs,
  FOCUS_RANGE,
  formatClock,
  formatMinutes,
  parsePomodoro,
  POMODORO_DEFAULTS,
  pomodoroAt,
  REST_RANGE,
  serializePomodoro,
  sessionLength,
  sessionTitle,
  totalMinutes,
} from './timer';

const MIN = 60_000;

describe('the running clock', () => {
  it('counts from started_at, also across a reload', () => {
    expect(elapsedMs('2030-11-27T10:00:00+01:00', Date.parse('2030-11-27T09:30:05Z'))).toBe(
      30 * MIN + 5000,
    );
  });

  it.each(['2030-11-27T12:00:00+01:00', 'not a date'])('is 0 for %j', (start) => {
    expect(elapsedMs(start, Date.parse('2030-11-27T10:00:00Z'))).toBe(0);
  });

  it.each([
    [0, '0:00'],
    [999, '0:00'],
    [5000, '0:05'],
    [12 * MIN + 5000, '12:05'],
    [62 * MIN + 9000, '1:02:09'],
    [13 * 60 * MIN, '13:00:00'],
    [-5, '0:00'],
    [Number.NaN, '0:00'],
  ])('shows %s ms as %j', (ms, text) => {
    expect(formatClock(ms)).toBe(text);
  });
});

describe('minutes', () => {
  it.each([
    [0, '0 min'],
    [25, '25 min'],
    [60, '1 h'],
    [65, '1 h 05 min'],
    [-3, '0 min'],
    [Number.NaN, '0 min'],
  ])('shows %s as %j', (minutes, text) => {
    expect(formatMinutes(minutes)).toBe(text);
  });

  it('says that a stopped session under a minute counts as nothing', () => {
    expect(sessionLength({ ended_at: '2030-11-27T10:00:30+01:00', minutes: 0 })).toBe(
      'under 1 min',
    );
    expect(sessionLength({ ended_at: null, minutes: 0 })).toBe('0 min');
    expect(sessionLength({ ended_at: '2030-11-27T11:00:00+01:00', minutes: 50 })).toBe('50 min');
  });

  it('names a session by its course', () => {
    expect(sessionTitle({ course_key: '2030W-1', course_title: 'Algo' })).toBe('Algo');
    expect(sessionTitle({ course_key: '2030W-1', course_title: '  ' })).toBe('2030W-1');
    expect(sessionTitle({ course_key: null, course_title: null })).toBe('No course');
  });
});

describe('bars', () => {
  it('measures the days against the longest one', () => {
    const bars = dayBars([
      { date: '2030-11-26', minutes: 30 },
      { date: '2030-11-27', minutes: 120 },
      { date: '2030-11-28', minutes: 0 },
    ]);
    expect(bars.map((b) => b.share)).toEqual([25, 100, 0]);
  });

  it('draws nothing for an empty week', () => {
    expect(dayBars([{ date: '2030-11-26', minutes: 0 }]).map((b) => b.share)).toEqual([0]);
  });

  it('leaves out courses without time and broken numbers', () => {
    const bars = courseBars([
      { course_key: 'a', title: 'A', minutes: 50 },
      { course_key: null, title: null, minutes: 0 },
      { course_key: 'b', title: 'B', minutes: Number.NaN },
    ]);
    expect(bars.map((b) => [b.course_key, b.share])).toEqual([['a', 100]]);
  });

  it('adds up the minutes', () => {
    expect(totalMinutes([{ minutes: 5 }, { minutes: Number.NaN }, { minutes: 20 }])).toBe(25);
  });
});

describe('pomodoro', () => {
  const settings = { focus: 25, rest: 5 };

  it.each([
    [0, 'focus', 1, 25 * MIN],
    [25 * MIN - 1, 'focus', 1, 1],
    [25 * MIN, 'break', 1, 5 * MIN],
    [30 * MIN, 'focus', 2, 25 * MIN],
    [57 * MIN, 'break', 2, 3 * MIN],
  ] as const)('at %s ms it is %s, round %s', (since, phase, round, remainingMs) => {
    expect(pomodoroAt(1000, settings, 1000 + since)).toEqual({ phase, round, remainingMs });
  });

  it('starts with a focus whatever the clock says', () => {
    expect(pomodoroAt(1000, settings, 0)).toMatchObject({ phase: 'focus', round: 1 });
  });

  it('keeps settings within their range', () => {
    expect(clampMinutes('50', FOCUS_RANGE)).toBe(50);
    expect(clampMinutes(0, FOCUS_RANGE)).toBe(1);
    expect(clampMinutes(999, REST_RANGE)).toBe(60);
    expect(clampMinutes(4.6, REST_RANGE)).toBe(5);
    expect(clampMinutes('', REST_RANGE)).toBeNull();
    expect(clampMinutes('x', REST_RANGE)).toBeNull();
  });

  it('starts with 25/5 and the sound off', () => {
    expect(parsePomodoro(null)).toEqual({ settings: POMODORO_DEFAULTS, startedAt: null });
    expect(POMODORO_DEFAULTS).toEqual({ focus: 25, rest: 5, sound: false });
  });

  it.each(['{', '[]', '"x"', '{"focus":"a","rest":-4,"sound":"yes","startedAt":-1}'])(
    'turns stored garbage %j into something valid',
    (stored) => {
      const parsed = parsePomodoro(stored);
      expect(parsed.startedAt).toBeNull();
      expect(parsed.settings.sound).toBe(false);
      expect(parsed.settings.focus).toBe(25);
      expect([1, 5]).toContain(parsed.settings.rest);
    },
  );

  it('reads back what it stored', () => {
    const stored = { settings: { focus: 50, rest: 10, sound: true }, startedAt: 123456 };
    expect(parsePomodoro(serializePomodoro(stored))).toEqual(stored);
  });
});
