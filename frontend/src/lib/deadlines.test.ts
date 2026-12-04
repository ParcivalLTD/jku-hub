import { describe, expect, it } from 'vitest';
import type { Deadline } from './api/types';
import type { DeadlineFilter, PendingPatch } from './deadlines';
import {
  courseOf,
  courseOptions,
  dueUrgency,
  filterDeadlines,
  groupByUrgency,
  isOverdue,
  moduleLabel,
  moduleOptions,
  moodleNote,
  NO_COURSE,
  NO_FILTER,
  overlayPatches,
  replaceDeadline,
  URGENCY_LABEL,
  URGENCY_ORDER,
  urgencyOf,
} from './deadlines';

const BASE: Deadline = {
  id: 1,
  title: 'Uebungsblatt 1',
  module: 'assign',
  course_name: 'Seminar Testing',
  lva_nrs: ['999.001'],
  due: '2026-12-04T10:00:00Z',
  url: null,
  done: false,
  hidden: false,
  overdue: false,
  moodle_open: true,
  first_seen_at: '2026-11-20T08:00:00Z',
  source: 'test',
  course_key: null,
};

function makeDeadline(overrides: Partial<Deadline> = {}): Deadline {
  return { ...BASE, ...overrides };
}

// Vienna is UTC+1 in late November: 09:00Z is 10:00 on Friday 27 Nov.
const NOW = '2026-11-27T09:00:00Z';
const ALL: DeadlineFilter = { ...NO_FILTER, showDone: true, showHidden: true };

describe('constants', () => {
  it('orders the urgency groups from most to least urgent', () => {
    expect(URGENCY_ORDER).toEqual([
      'overdue',
      'today',
      'tomorrow',
      'week',
      'later',
      'past',
      'done',
      'hidden',
    ]);
  });

  it('has human labels for the groups', () => {
    expect(URGENCY_LABEL.today).toBe('Due today');
    expect(URGENCY_LABEL.week).toBe('Next 7 days');
    expect(URGENCY_LABEL.hidden).toBe('Hidden');
  });

  it('has an empty filter with done and hidden hidden', () => {
    expect(NO_FILTER).toEqual({
      course: '',
      module: '',
      text: '',
      showDone: false,
      showHidden: false,
    });
    expect(NO_COURSE).toBe('No course');
  });
});

describe('moduleLabel', () => {
  it('maps known modules to their labels', () => {
    expect(moduleLabel('quiz')).toBe('Quiz');
    expect(moduleLabel('assign')).toBe('Assignment');
  });

  it('maps an unknown module to Other', () => {
    expect(moduleLabel('nonsense')).toBe('Other');
  });
});

describe('courseOf', () => {
  it('returns the course name', () => {
    expect(courseOf(makeDeadline({ course_name: 'Seminar Testing' }))).toBe('Seminar Testing');
  });

  it('returns NO_COURSE when there is no course name', () => {
    expect(courseOf(makeDeadline({ course_name: null }))).toBe('No course');
  });
});

describe('moodleNote', () => {
  it('never claims that something was submitted', () => {
    expect(moodleNote(makeDeadline({ moodle_open: false }))).toBe(
      'No longer open in Moodle (submitted or closed)',
    );
  });

  it.each([true, null])('says nothing if moodle_open is %s', (open) => {
    expect(moodleNote(makeDeadline({ moodle_open: open }))).toBeNull();
  });
});

describe('isOverdue', () => {
  it('is false for a done deadline even when flagged overdue', () => {
    expect(isOverdue(makeDeadline({ done: true, overdue: true }), NOW)).toBe(false);
  });

  it('trusts the overdue flag even if the due date is in the future', () => {
    expect(isOverdue(makeDeadline({ overdue: true }), NOW)).toBe(true);
  });

  it('is true when the due date has passed on the clock', () => {
    expect(isOverdue(makeDeadline({ due: '2026-11-27T08:00:00Z' }), NOW)).toBe(true);
  });

  it.each([false, null])('is false once the due date has passed if moodle_open is %s', (open) => {
    const past = makeDeadline({ due: '2026-11-27T08:00:00Z', moodle_open: open });
    expect(isOverdue(past, NOW)).toBe(false);
  });

  it('is false for a future due date without the flag', () => {
    expect(isOverdue(makeDeadline(), NOW)).toBe(false);
  });
});

describe('dueUrgency', () => {
  it('is overdue for a past due date', () => {
    expect(dueUrgency(makeDeadline({ due: '2026-11-26T12:00:00Z' }), NOW)).toBe('overdue');
  });

  it.each([false, null])('is only past, not overdue, if moodle_open is %s', (open) => {
    const past = makeDeadline({ due: '2026-11-26T12:00:00Z', moodle_open: open });
    expect(dueUrgency(past, NOW)).toBe('past');
  });

  it('goes by the Vienna day, not the UTC day', () => {
    expect(dueUrgency(makeDeadline({ due: '2026-11-27T22:59:00Z' }), NOW)).toBe('today');
    expect(dueUrgency(makeDeadline({ due: '2026-11-27T23:01:00Z' }), NOW)).toBe('tomorrow');
  });

  it('is overdue when the API flag says so, even with a future due date', () => {
    expect(dueUrgency(makeDeadline({ overdue: true }), NOW)).toBe('overdue');
  });

  it('is today for a later time on the same Vienna day', () => {
    expect(dueUrgency(makeDeadline({ due: '2026-11-27T20:00:00Z' }), NOW)).toBe('today');
  });

  it('is tomorrow for the next Vienna day', () => {
    expect(dueUrgency(makeDeadline({ due: '2026-11-28T10:00:00Z' }), NOW)).toBe('tomorrow');
  });

  it('is week up to 7 days ahead and later beyond that', () => {
    expect(dueUrgency(makeDeadline({ due: '2026-12-04T10:00:00Z' }), NOW)).toBe('week');
    expect(dueUrgency(makeDeadline({ due: '2026-12-05T10:00:00Z' }), NOW)).toBe('later');
  });

  it('ignores the done flag', () => {
    expect(dueUrgency(makeDeadline({ done: true, due: '2026-11-28T10:00:00Z' }), NOW)).toBe(
      'tomorrow',
    );
  });
});

describe('urgencyOf', () => {
  it('returns hidden for a hidden deadline', () => {
    expect(urgencyOf(makeDeadline({ hidden: true }), NOW)).toBe('hidden');
  });

  it('returns done for a done deadline', () => {
    expect(urgencyOf(makeDeadline({ done: true }), NOW)).toBe('done');
  });

  it('gives hidden precedence over done', () => {
    expect(urgencyOf(makeDeadline({ done: true, hidden: true }), NOW)).toBe('hidden');
  });

  it('gives the due-date group for an open deadline', () => {
    expect(urgencyOf(makeDeadline({ due: '2026-11-28T10:00:00Z' }), NOW)).toBe('tomorrow');
  });

  it('keeps a just-toggled done deadline in its due-date group', () => {
    const d = makeDeadline({ done: true, due: '2026-11-28T10:00:00Z' });
    expect(urgencyOf(d, NOW, new Set([d.id]))).toBe('tomorrow');
  });

  it('keeps a just-toggled hidden deadline in its due-date group', () => {
    const d = makeDeadline({ hidden: true, due: '2026-11-28T10:00:00Z' });
    expect(urgencyOf(d, NOW, new Set([d.id]))).toBe('tomorrow');
  });
});

describe('groupByUrgency', () => {
  const item1 = makeDeadline({ id: 1, due: '2026-11-28T10:00:00Z' });
  const item2 = makeDeadline({ id: 2, due: '2026-11-27T20:00:00Z' });
  const item3 = makeDeadline({ id: 3, due: '2026-11-28T10:00:00Z' });
  const item4 = makeDeadline({ id: 4, done: true });
  const item5 = makeDeadline({ id: 5, hidden: true });

  it('groups in urgency order, dropping empty groups', () => {
    expect(groupByUrgency([item1, item2, item3, item4, item5], NOW)).toEqual([
      { urgency: 'today', label: 'Due today', items: [item2] },
      { urgency: 'tomorrow', label: 'Due tomorrow', items: [item1, item3] },
      { urgency: 'done', label: 'Done', items: [item4] },
      { urgency: 'hidden', label: 'Hidden', items: [item5] },
    ]);
  });

  it('breaks ties on the same due date by id', () => {
    const groups = groupByUrgency([item3, item1], NOW);
    expect(groups[0]?.items.map((d) => d.id)).toEqual([1, 3]);
  });

  it('returns no groups for an empty list', () => {
    expect(groupByUrgency([], NOW)).toEqual([]);
  });
});

describe('filterDeadlines', () => {
  const list: readonly Deadline[] = [
    makeDeadline({ id: 1, title: 'Uebungsblatt 1' }),
    makeDeadline({ id: 2, title: 'Quiz Kapitel 2', module: 'quiz', done: true }),
    makeDeadline({ id: 3, title: 'Forum Beitrag', module: 'forum', hidden: true }),
    makeDeadline({ id: 4, title: 'Lektuere', course_name: null, lva_nrs: ['888.002'] }),
    makeDeadline({
      id: 5,
      title: 'Quiz Kapitel 5',
      module: 'quiz',
      course_name: 'Vorlesung Test',
    }),
  ];

  it('hides done and hidden deadlines by default', () => {
    expect(filterDeadlines(list, NO_FILTER)).toEqual([list[0], list[3], list[4]]);
  });

  it('shows done deadlines when showDone is set', () => {
    expect(filterDeadlines(list, { ...NO_FILTER, showDone: true })).toEqual([
      list[0],
      list[1],
      list[3],
      list[4],
    ]);
  });

  it('shows hidden deadlines when showHidden is set', () => {
    expect(filterDeadlines(list, { ...NO_FILTER, showHidden: true })).toEqual([
      list[0],
      list[2],
      list[3],
      list[4],
    ]);
  });

  it('keeps a just-toggled done deadline visible', () => {
    expect(filterDeadlines(list, NO_FILTER, new Set([2]))).toEqual([
      list[0],
      list[1],
      list[3],
      list[4],
    ]);
  });

  it('returns everything in order when both flags are set', () => {
    expect(filterDeadlines(list, ALL)).toEqual(list);
  });

  it('filters by course name, with a missing course as NO_COURSE', () => {
    expect(filterDeadlines(list, { ...ALL, course: 'Seminar Testing' })).toEqual([
      list[0],
      list[1],
      list[2],
    ]);
    expect(filterDeadlines(list, { ...ALL, course: NO_COURSE })).toEqual([list[3]]);
  });

  it('filters by module', () => {
    expect(filterDeadlines(list, { ...ALL, module: 'quiz' })).toEqual([list[1], list[4]]);
  });

  it('matches the text case-insensitively against title', () => {
    expect(filterDeadlines(list, { ...ALL, text: 'blatt' })).toEqual([list[0]]);
    expect(filterDeadlines(list, { ...ALL, text: 'QUIZ' })).toEqual([list[1], list[4]]);
  });

  it('matches the text against the course name and LVA numbers', () => {
    expect(filterDeadlines(list, { ...ALL, text: 'vorlesung' })).toEqual([list[4]]);
    expect(filterDeadlines(list, { ...ALL, text: '999.00' })).toEqual([
      list[0],
      list[1],
      list[2],
      list[4],
    ]);
  });

  it('ignores whitespace-only text', () => {
    expect(filterDeadlines(list, { ...NO_FILTER, text: '   ' })).toEqual([
      list[0],
      list[3],
      list[4],
    ]);
  });

  it('returns nothing when no text matches', () => {
    expect(filterDeadlines(list, { ...ALL, text: 'no match' })).toEqual([]);
  });

  it('combines filters', () => {
    expect(filterDeadlines(list, { ...ALL, module: 'quiz', text: 'kapitel 5' })).toEqual([list[4]]);
  });
});

describe('courseOptions', () => {
  it('returns unique course names sorted, with NO_COURSE included', () => {
    const list = [
      makeDeadline({ course_name: 'Zeta Kurs' }),
      makeDeadline({ course_name: 'Alpha Kurs' }),
      makeDeadline({ course_name: null }),
      makeDeadline({ course_name: 'Alpha Kurs' }),
    ];
    expect(courseOptions(list)).toEqual(['Alpha Kurs', 'No course', 'Zeta Kurs']);
  });
});

describe('moduleOptions', () => {
  it('returns unique modules sorted by their labels', () => {
    const list = [
      makeDeadline({ module: 'quiz' }),
      makeDeadline({ module: 'assign' }),
      makeDeadline({ module: 'forum' }),
      makeDeadline({ module: 'quiz' }),
    ];
    expect(moduleOptions(list)).toEqual(['assign', 'forum', 'quiz']);
  });
});

describe('overlayPatches', () => {
  const list: readonly Deadline[] = [makeDeadline({ id: 1 }), makeDeadline({ id: 2 })];

  it('applies a pending patch to the matching deadline only', () => {
    const pending: PendingPatch[] = [{ key: 1, id: 2, patch: { done: true } }];
    const result = overlayPatches(list, pending);
    expect(result[1]).toEqual({ ...list[1], done: true });
    expect(result[0]).toBe(list[0]);
  });

  it('lets the last patch of the same field win', () => {
    const pending: PendingPatch[] = [
      { key: 1, id: 1, patch: { done: true } },
      { key: 2, id: 1, patch: { done: false } },
    ];
    expect(overlayPatches(list, pending)[0]?.done).toBe(false);
  });

  it('applies several patches for the same id in order', () => {
    const pending: PendingPatch[] = [
      { key: 1, id: 1, patch: { done: true } },
      { key: 2, id: 1, patch: { hidden: true } },
    ];
    const result = overlayPatches(list, pending);
    expect(result[0]?.done).toBe(true);
    expect(result[0]?.hidden).toBe(true);
  });

  it('returns the server list unchanged when nothing is pending', () => {
    expect(overlayPatches(list, [])).toEqual(list);
  });

  it('does not touch the server data, so dropping the patch rolls back', () => {
    const pending: PendingPatch[] = [{ key: 1, id: 2, patch: { done: true } }];
    const overlaid = overlayPatches(list, pending);
    expect(overlaid[1]?.done).toBe(true);
    expect(list[1]?.done).toBe(false);
    expect(overlayPatches(list, [])[1]?.done).toBe(false);
  });

  it('ignores patches for ids that are not in the list', () => {
    const pending: PendingPatch[] = [{ key: 1, id: 999, patch: { done: true } }];
    expect(overlayPatches(list, pending)).toEqual(list);
  });
});

describe('replaceDeadline', () => {
  it('replaces the deadline with the same id and keeps the order', () => {
    const list = [makeDeadline({ id: 1 }), makeDeadline({ id: 2 })];
    const updated = makeDeadline({ id: 1, title: 'Neuer Titel' });
    expect(replaceDeadline(list, updated)).toEqual([updated, list[1]]);
  });

  it('leaves the list unchanged when the id is not found', () => {
    const list = [makeDeadline({ id: 1 })];
    expect(replaceDeadline(list, makeDeadline({ id: 999 }))).toEqual(list);
  });
});
