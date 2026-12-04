import { describe, expect, it } from 'vitest';
import {
  DAY,
  dateKey,
  daysBetween,
  formatDateTime,
  formatDay,
  formatAgo,
  formatDistance,
  formatMoment,
  formatRange,
  formatRelativeDay,
  formatTime,
  formatTimeRange,
  formatWeekSpan,
  hasBegun,
  hasPassed,
  HOUR,
  isDateKey,
  isoWeek,
  MINUTE,
  mondayOf,
  minutesOfDay,
  toMs,
  weekdayIndex,
  weekdayName,
  addDays,
  sentence,
} from './time';

describe('formatTime', () => {
  it('returns Vienna winter time (+01:00)', () => {
    expect(formatTime('2026-01-05T10:30:00Z')).toBe('11:30');
  });
  it('returns Vienna summer time (+02:00)', () => {
    expect(formatTime('2026-06-15T10:30:00Z')).toBe('12:30');
  });
  it('reads the offset the API sends', () => {
    expect(formatTime('2026-11-27T10:15:00+01:00')).toBe('10:15');
    expect(formatTime('2026-06-15T10:15:00+02:00')).toBe('10:15');
    expect(formatTime('2026-11-27T18:15:00+09:00')).toBe('10:15');
  });
  it('writes midnight as 00:00', () => {
    expect(formatTime('2026-11-27T00:00:00+01:00')).toBe('00:00');
  });
  it('handles invalid input', () => {
    expect(formatTime('nope')).toBe('--:--');
  });
});

describe('Europe/Vienna DST switches', () => {
  it('2026-03-29: 00:59:59 UTC is 01:59 CET, 01:00 UTC is 03:00 CEST', () => {
    expect(formatTime('2026-03-29T00:59:59Z')).toBe('01:59');
    expect(formatTime('2026-03-29T01:00:00Z')).toBe('03:00');
  });
  it('2026-10-25: 00:59:59 UTC is 02:59 CEST, 01:00 UTC is 02:00 CET', () => {
    expect(formatTime('2026-10-25T00:59:59Z')).toBe('02:59');
    expect(formatTime('2026-10-25T01:00:00Z')).toBe('02:00');
  });
  it('keeps the spring day key when the wall clock starts at 01:30 CET', () => {
    expect(dateKey('2026-03-29T00:30:00Z')).toBe('2026-03-29');
    expect(minutesOfDay('2026-03-29T00:30:00Z')).toBe(90);
  });
  it('counts the autumn day from 00:30 CEST', () => {
    expect(dateKey('2026-10-24T22:30:00Z')).toBe('2026-10-25');
    expect(minutesOfDay('2026-10-24T22:30:00Z')).toBe(30);
  });
  it('uses +02:00 in summer and +01:00 in winter', () => {
    expect(minutesOfDay('2026-06-15T21:45:00Z')).toBe(23 * 60 + 45);
    expect(formatTime('2026-12-01T10:30:00Z')).toBe('11:30');
  });
});

describe('dateKey', () => {
  it('returns YYYY-MM-DD', () => {
    expect(dateKey('2026-01-05T10:30:00Z')).toBe('2026-01-05');
  });
  it('uses the Vienna day across midnight', () => {
    expect(dateKey('2026-03-28T23:30:00Z')).toBe('2026-03-29');
    expect(dateKey('2026-12-31T23:30:00Z')).toBe('2027-01-01');
  });
  it('handles invalid input', () => {
    expect(dateKey('nope')).toBe('');
  });
});

describe('minutesOfDay', () => {
  it('returns minutes from midnight on the Vienna wall clock', () => {
    expect(minutesOfDay('2026-01-05T10:30:00Z')).toBe(690);
  });
  it('gives 30 just after Vienna midnight', () => {
    expect(minutesOfDay('2026-03-28T23:30:00Z')).toBe(30);
    expect(minutesOfDay('2026-12-31T23:30:00Z')).toBe(30);
  });
  it('returns 0 for invalid input', () => {
    expect(minutesOfDay('nope')).toBe(0);
  });
});
describe('toMs', () => {
  it('handles number input', () => {
    expect(toMs(123456789000)).toBe(123456789000);
  });
  it('handles Date object', () => {
    expect(toMs(new Date(0))).toBe(0);
  });
  it('returns NaN for invalid string', () => {
    expect(Number.isNaN(toMs('nope'))).toBe(true);
  });
});
describe('isDateKey', () => {
  it('validates Feb 29 leap year', () => {
    expect(isDateKey('2028-02-29')).toBe(true);
  });
  it('rejects invalid dates', () => {
    expect(isDateKey('2026-02-29')).toBe(false);
    expect(isDateKey('2026-1-05')).toBe(false);
    expect(isDateKey('2026-02-31')).toBe(false);
  });
  it('handles null and undefined', () => {
    expect(isDateKey(null)).toBe(false);
    expect(isDateKey(undefined)).toBe(false);
  });
});
describe('addDays', () => {
  it('adds one day to Jan 31', () => {
    expect(addDays('2026-01-31', 1)).toBe('2026-02-01');
  });
  it('crosses year boundary', () => {
    expect(addDays('2026-12-31', 1)).toBe('2027-01-01');
  });
  it('goes back one day from Feb 28 (non-leap)', () => {
    expect(addDays('2026-03-01', -1)).toBe('2026-02-28');
  });
  it('handles leap year', () => {
    expect(addDays('2024-02-28', 1)).toBe('2024-02-29');
  });
  it('adds 35 days to Nov 27', () => {
    expect(addDays('2026-11-27', 35)).toBe('2027-01-01');
  });
  it('adds across a DST switch without shifting the day', () => {
    expect(addDays('2026-03-28', 1)).toBe('2026-03-29');
    expect(addDays('2026-10-24', 1)).toBe('2026-10-25');
  });
  it('throws RangeError on invalid date', () => {
    expect(() => addDays('2026-02-31', 1)).toThrow(RangeError);
  });
});
describe('daysBetween', () => {
  it('calculates forward', () => {
    expect(daysBetween('2026-01-05', '2026-01-08')).toBe(3);
  });
  it('calculates backward', () => {
    expect(daysBetween('2026-03-01', '2026-02-28')).toBe(-1);
  });
  it('calculates consecutive days', () => {
    expect(daysBetween('2026-03-28', '2026-03-29')).toBe(1);
  });
});
describe('weekdayIndex', () => {
  it('returns Monday index', () => {
    expect(weekdayIndex('2026-11-23')).toBe(0);
  });
  it('returns Friday index', () => {
    expect(weekdayIndex('2026-11-27')).toBe(4);
  });
  it('returns Sunday index', () => {
    expect(weekdayIndex('2026-11-29')).toBe(6);
  });
});
describe('mondayOf', () => {
  it('returns current Monday', () => {
    expect(mondayOf('2026-11-29')).toBe('2026-11-23');
  });
  it('is idempotent', () => {
    expect(mondayOf('2026-11-23')).toBe('2026-11-23');
  });
  it('handles cross-year', () => {
    expect(mondayOf('2027-01-01')).toBe('2026-12-28');
  });
});
describe('isoWeek', () => {
  it('returns week number in Nov', () => {
    expect(isoWeek('2026-11-27')).toBe(48);
  });
  it('handles end of year', () => {
    expect(isoWeek('2026-12-28')).toBe(53);
    expect(isoWeek('2026-12-31')).toBe(53);
    expect(isoWeek('2027-01-03')).toBe(53);
  });
  it('handles new year', () => {
    expect(isoWeek('2027-01-04')).toBe(1);
  });
  it('keeps Sunday 2027-01-10 in week 1 and starts week 2 on Monday', () => {
    expect(isoWeek('2027-01-10')).toBe(1);
    expect(isoWeek('2027-01-11')).toBe(2);
  });
});
describe('weekdayName', () => {
  it('returns short weekday', () => {
    expect(weekdayName('2026-11-27')).toBe('Fri');
  });
  it('returns long weekday', () => {
    expect(weekdayName('2026-11-27', 'long')).toBe('Friday');
  });
});
describe('formatDay', () => {
  it('formats short today', () => {
    expect(formatDay('2026-11-27')).toBe('Fri 27 Nov');
  });
  it('formats long today with different year', () => {
    expect(formatDay('2027-01-04', '2026-12-28')).toBe('Mon 4 Jan 2027');
  });
  it('handles invalid date', () => {
    expect(formatDay('2026-02-31')).toBe('Unknown date');
  });
});
describe('formatRelativeDay', () => {
  it('returns Today', () => {
    expect(formatRelativeDay('2026-11-29', '2026-11-29')).toBe('Today');
  });
  it('returns Tomorrow', () => {
    expect(formatRelativeDay('2026-11-30', '2026-11-29')).toBe('Tomorrow');
  });
  it('returns Yesterday', () => {
    expect(formatRelativeDay('2026-11-28', '2026-11-29')).toBe('Yesterday');
  });
  it('formats date far away', () => {
    expect(formatRelativeDay('2026-12-05', '2026-11-29')).toBe('Sat 5 Dec');
  });
  it('handles cross-year tomorrow', () => {
    expect(formatRelativeDay('2027-01-01', '2026-12-31')).toBe('Tomorrow');
  });
});
describe('formatDateTime', () => {
  it('formats date time today', () => {
    expect(formatDateTime('2026-11-27T09:15:00Z')).toBe('Fri 27 Nov, 10:15');
  });
});
describe('formatTimeRange', () => {
  it('formats same day range', () => {
    expect(formatTimeRange('2026-11-27T09:15:00Z', '2026-11-27T10:45:00Z')).toBe(
      '10:15\u201311:45',
    );
  });
  it('formats cross-day range', () => {
    expect(formatTimeRange('2026-11-27T22:30:00Z', '2026-11-28T00:30:00Z')).toBe(
      '23:30\u201301:30',
    );
  });
  it('names the end date from 24 hours on', () => {
    expect(formatTimeRange('2026-11-27T22:30:00Z', '2026-11-28T22:30:00Z')).toBe(
      '23:30 \u2013 Sat 28 Nov, 23:30',
    );
  });
  it('shows one time when there is no duration', () => {
    expect(formatTimeRange('2026-11-27T09:15:00Z', '2026-11-27T10:15:00+01:00')).toBe('10:15');
  });
});
describe('formatRange', () => {
  it('formats same day range with date', () => {
    expect(formatRange('2026-11-27T09:15:00Z', '2026-11-27T10:45:00Z')).toBe(
      'Fri 27 Nov, 10:15\u201311:45',
    );
  });
});
describe('formatWeekSpan', () => {
  it('formats late week in Nov', () => {
    expect(formatWeekSpan('2026-11-30')).toBe('30 Nov \u2013 6 Dec 2026');
  });
  it('formats Dec 7', () => {
    expect(formatWeekSpan('2026-12-07')).toBe('7 \u2013 13 Dec 2026');
  });
  it('formats end of year', () => {
    expect(formatWeekSpan('2026-12-28')).toBe('28 Dec 2026 \u2013 3 Jan 2027');
  });
});
describe('sentence', () => {
  it('turns a backend fragment into a sentence', () => {
    expect(sentence('the session has expired; no credentials')).toBe(
      'The session has expired; no credentials.',
    );
  });
  it('leaves a finished sentence alone', () => {
    expect(sentence('Is it running?')).toBe('Is it running?');
    expect(sentence('  überfällig. ')).toBe('Überfällig.');
  });
  it('keeps nothing as nothing', () => {
    expect(sentence('   ')).toBe('');
  });
});
describe('formatAgo', () => {
  const now = '2026-11-27T09:00:00Z';
  it('never calls something that already happened the future', () => {
    expect(formatAgo(toMs(now) + 30_000, now)).toBe('just now');
    expect(formatAgo(toMs(now) + 5 * MINUTE, now)).toBe('just now');
  });
  it('is the plain distance for past times', () => {
    expect(formatAgo(toMs(now) - 5 * MINUTE, now)).toBe('5 min ago');
  });
  it('stays empty for an invalid time', () => {
    expect(formatAgo('nonsense', now)).toBe('');
  });
});
describe('formatDistance', () => {
  const now = '2026-11-27T09:00:00Z';
  it('returns under 1 min in future', () => {
    expect(formatDistance(toMs(now) + MINUTE / 2, now)).toBe('in under 1 min');
  });
  it('returns just now for zero', () => {
    expect(formatDistance(toMs(now), now)).toBe('just now');
  });
  it('returns just now in past', () => {
    expect(formatDistance(toMs(now) - MINUTE / 2, now)).toBe('just now');
  });
  it('handles specific minutes', () => {
    expect(formatDistance(toMs(now) + MINUTE * 30, now)).toBe('in 30 min');
  });
  it('handles minutes past', () => {
    expect(formatDistance(toMs(now) - MINUTE * 10, now)).toBe('10 min ago');
  });
  it('handles 2 hours', () => {
    expect(formatDistance(toMs(now) + HOUR * 2, now)).toBe('in 2 h');
  });
  it('handles 2 hours 30 min', () => {
    expect(formatDistance(toMs(now) + HOUR * 2 + MINUTE * 30, now)).toBe('in 2 h 30 min');
  });
  it('handles 8 hours', () => {
    expect(formatDistance(toMs(now) + HOUR * 8, now)).toBe('in 8 h');
  });
  it('handles days and hours', () => {
    expect(formatDistance(toMs(now) + DAY * 2 + HOUR * 5, now)).toBe('in 2 d 5 h');
  });
  it('handles 3 days', () => {
    expect(formatDistance(toMs(now) + DAY * 3 + HOUR * 5, now)).toBe('in 3 d');
  });
  it('handles days past', () => {
    expect(formatDistance(toMs(now) - DAY * 2, now)).toBe('2 d ago');
  });
  it('handles invalid string input', () => {
    expect(formatDistance('nope', now)).toBe('');
  });
});

describe('moments that may be plain dates', () => {
  it('writes a time only where there is one', () => {
    expect(formatMoment('2030-11-27T09:15:00Z', '2030-11-01')).toBe('Wed 27 Nov, 10:15');
    expect(formatMoment('2030-11-27', '2030-11-01')).toBe('Wed 27 Nov');
    expect(formatMoment('2031-01-02', '2030-11-01')).toBe('Thu 2 Jan 2031');
    expect(formatMoment('nonsense')).toBe('Unknown time');
  });

  it('lets a date begin and end at midnight in Vienna', () => {
    expect(hasBegun('2030-11-27', '2030-11-26T22:59:59Z')).toBe(false);
    expect(hasBegun('2030-11-27', '2030-11-26T23:00:00Z')).toBe(true);
    expect(hasPassed('2030-11-27', '2030-11-27T22:59:59Z')).toBe(false);
    expect(hasPassed('2030-11-27', '2030-11-27T23:00:00Z')).toBe(true);
  });

  it('follows summer time', () => {
    expect(hasPassed('2030-07-27', '2030-07-27T21:59:59Z')).toBe(false);
    expect(hasPassed('2030-07-27', '2030-07-27T22:00:00Z')).toBe(true);
  });

  it('takes a moment as exactly that', () => {
    const at = '2030-11-27T10:00:00+01:00';
    expect(hasBegun(at, at)).toBe(true);
    expect(hasPassed(at, at)).toBe(false);
    expect(hasPassed(at, toMs(at) + 1)).toBe(true);
  });
});
