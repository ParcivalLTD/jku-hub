import { describe, expect, it } from 'vitest';
import type { SearchHit, SearchKind } from './api/types';
import { groupHits, hitTarget, MAX_QUERY, moveActive, normalizeQuery, resultText } from './search';

const KEY = '2030W-999.001';
const MOODLE = 'https://moodle.example.org/mod/assign/view.php?id=1';

function hit(kind: SearchKind, id = 1, extra: Partial<SearchHit> = {}): SearchHit {
  return { kind, id, title: `Hit ${id}`, subtitle: '', course_key: null, url: null, ...extra };
}

describe('normalizeQuery', () => {
  it('trims and joins white space', () => {
    expect(normalizeQuery('  algo \t\n 1 ')).toBe('algo 1');
  });

  it.each(['', ' ', 'a', ' a ', '\n'])('searches for nothing with %j', (text) => {
    expect(normalizeQuery(text)).toBe('');
  });

  it('searches from two characters on', () => {
    expect(normalizeQuery('ab')).toBe('ab');
  });

  it('never sends more than the maximum', () => {
    expect(normalizeQuery('x'.repeat(5000))).toHaveLength(MAX_QUERY);
    expect(normalizeQuery(`${'x'.repeat(MAX_QUERY - 1)} yyy`)).toBe('x'.repeat(MAX_QUERY - 1));
  });
});

describe('hitTarget', () => {
  it('opens the course page where the course is known', () => {
    for (const kind of ['course', 'event', 'deadline', 'exam'] as const) {
      expect(hitTarget(hit(kind, 1, { course_key: KEY, url: MOODLE }))).toEqual({
        type: 'course',
        param: KEY,
      });
    }
  });

  it('opens the list otherwise', () => {
    expect(hitTarget(hit('event'))).toEqual({ type: 'week' });
    expect(hitTarget(hit('deadline', 1, { url: MOODLE }))).toEqual({ type: 'deadlines' });
    expect(hitTarget(hit('exam'))).toEqual({ type: 'exams' });
    expect(hitTarget(hit('grade', 1, { course_key: KEY }))).toEqual({ type: 'grades' });
  });

  it('opens an activity in Moodle, or its course when it has no link', () => {
    expect(hitTarget(hit('activity', 1, { course_key: KEY, url: MOODLE }))).toEqual({
      type: 'external',
      url: MOODLE,
    });
    expect(hitTarget(hit('activity', 1, { course_key: KEY }))).toEqual({
      type: 'course',
      param: KEY,
    });
  });

  it('never opens anything but http(s) and real course keys', () => {
    expect(hitTarget(hit('activity', 1, { url: 'javascript:alert(1)' }))).toBeNull();
    expect(hitTarget(hit('course', 1, { course_key: '../../login' }))).toBeNull();
  });

  it('copes with a kind it does not know', () => {
    const odd = hit('forum' as SearchKind, 1, { course_key: KEY });
    expect(hitTarget(odd)).toEqual({ type: 'course', param: KEY });
  });
});

describe('groupHits', () => {
  it('groups by kind in a fixed order and keeps the API order within a kind', () => {
    const groups = groupHits([
      hit('grade', 1),
      hit('course', 2),
      hit('grade', 3),
      hit('event', 4),
      hit('course', 5),
    ]);
    expect(groups.map((g) => [g.label, g.hits.map((h) => h.hit.id)])).toEqual([
      ['Courses', [2, 5]],
      ['Grades', [1, 3]],
      ['Timetable', [4]],
    ]);
  });

  it('numbers the hits in the order they are shown', () => {
    const groups = groupHits([hit('grade', 1), hit('course', 2), hit('grade', 3)]);
    expect(groups.flatMap((g) => g.hits.map((h) => h.index))).toEqual([0, 1, 2]);
    expect(groups.flatMap((g) => g.hits.map((h) => h.hit.id))).toEqual([2, 1, 3]);
  });

  it('keeps hits of an unknown kind at the end', () => {
    const groups = groupHits([hit('forum' as SearchKind, 1), hit('activity', 2)]);
    expect(groups.map((g) => g.label)).toEqual(['Moodle activities', 'Other']);
  });

  it('is empty for no hits', () => {
    expect(groupHits([])).toEqual([]);
  });
});

describe('moveActive', () => {
  it('walks down, then back to the text field, then around', () => {
    expect(moveActive(-1, 3, 1)).toBe(0);
    expect(moveActive(0, 3, 1)).toBe(1);
    expect(moveActive(2, 3, 1)).toBe(-1);
  });

  it('walks up from the text field to the last option', () => {
    expect(moveActive(-1, 3, -1)).toBe(2);
    expect(moveActive(1, 3, -1)).toBe(0);
    expect(moveActive(0, 3, -1)).toBe(-1);
  });

  it('stays in the text field without options', () => {
    expect(moveActive(-1, 0, 1)).toBe(-1);
    expect(moveActive(-1, 0, -1)).toBe(-1);
  });

  it('recovers from an option that no longer exists', () => {
    expect(moveActive(7, 3, 1)).toBe(-1);
  });
});

describe('resultText', () => {
  it.each([
    [0, 'No results'],
    [1, '1 result'],
    [50, '50 results'],
  ])('%d is %s', (count, text) => {
    expect(resultText(count)).toBe(text);
  });
});
