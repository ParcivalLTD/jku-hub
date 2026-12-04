import { describe, expect, it } from 'vitest';
import type { Activity, Deadline, HubEvent } from './api/types';
import {
  activityLabel,
  countNew,
  courseFacts,
  filledSections,
  splitDeadlines,
  splitEvents,
} from './courses';

const NOW = '2030-11-27T10:00:00+01:00';

function event(id: number, start: string, end: string): HubEvent {
  return {
    id,
    kind: 'course',
    title: `Event ${id}`,
    lva_nr: null,
    course_type: null,
    lecturer: null,
    start,
    end,
    location: null,
    room: null,
    status: 'scheduled',
    change: null,
    source: 'test',
    course_key: null,
  };
}

function deadline(id: number, due: string, extra: Partial<Deadline> = {}): Deadline {
  return {
    id,
    title: `Deadline ${id}`,
    module: 'assign',
    course_name: null,
    lva_nrs: [],
    due,
    url: null,
    done: false,
    hidden: false,
    overdue: false,
    moodle_open: null,
    first_seen_at: NOW,
    source: 'test',
    course_key: null,
    ...extra,
  };
}

const activity = (id: number, is_new = false): Activity => ({
  id,
  name: `Activity ${id}`,
  module: 'resource',
  url: null,
  first_seen_at: NOW,
  is_new,
});

describe('courseFacts', () => {
  const facts = { course_type: 'VO', lva_nr: '999.001', term: '2030W', ects: 4.5 };

  it('lists what is known', () => {
    expect(courseFacts({ ...facts, hours_per_week: 2 })).toBe(
      'VO · LVA 999.001 · 2030W · 4.5 ECTS · 2 hours per week',
    );
    expect(courseFacts({ ...facts, hours_per_week: 1 })).toContain('1 hour per week');
  });

  it('leaves out what is not', () => {
    expect(courseFacts({ ...facts, course_type: null, ects: null })).toBe('LVA 999.001 · 2030W');
    expect(courseFacts({ ...facts, hours_per_week: null })).toBe(
      'VO · LVA 999.001 · 2030W · 4.5 ECTS',
    );
  });

  it('shows zero as a number, not as unknown', () => {
    expect(courseFacts({ ...facts, ects: 0 })).toContain('0 ECTS');
  });
});

describe('activityLabel', () => {
  it.each([
    ['resource', 'File'],
    ['assign', 'Assignment'],
    ['forum', 'Forum'],
    ['hvp', 'Hvp'],
    ['constructor', 'Constructor'],
    ['', ''],
  ])('%s is %s', (module, label) => {
    expect(activityLabel(module)).toBe(label);
  });
});

describe('sections', () => {
  const empty = { title: 'Empty', activities: [] };
  const filled = { title: null, activities: [activity(1, true), activity(2), activity(3, true)] };

  it('drops sections without activities', () => {
    expect(filledSections([empty, filled, empty])).toEqual([filled]);
  });

  it('counts the new activities', () => {
    expect(countNew([empty, filled])).toBe(2);
    expect(countNew([])).toBe(0);
  });
});

describe('splitEvents', () => {
  const past = event(1, '2030-11-20T08:30:00+01:00', '2030-11-20T10:00:00+01:00');
  const older = event(2, '2030-11-13T08:30:00+01:00', '2030-11-13T10:00:00+01:00');
  const running = event(3, '2030-11-27T09:00:00+01:00', '2030-11-27T10:30:00+01:00');
  const next = event(4, '2030-12-04T08:30:00+01:00', '2030-12-04T10:00:00+01:00');

  it('puts running and upcoming dates first, the soonest on top', () => {
    const { upcoming, past: over } = splitEvents([next, older, running, past], NOW);
    expect(upcoming.map((e) => e.id)).toEqual([3, 4]);
    expect(over.map((e) => e.id)).toEqual([1, 2]);
  });

  it('is over from its end on', () => {
    expect(splitEvents([running], running.end).past).toHaveLength(1);
    expect(splitEvents([running], '2030-11-27T10:29:59+01:00').upcoming).toHaveLength(1);
  });

  it('compares moments, not texts', () => {
    const utc = event(5, '2030-11-27T08:30:00Z', '2030-11-27T09:30:00Z');
    expect(splitEvents([utc], NOW).upcoming).toHaveLength(1);
  });
});

describe('splitDeadlines', () => {
  const soon = deadline(1, '2030-11-28T12:00:00+01:00');
  const later = deadline(2, '2030-12-20T12:00:00+01:00');
  const missed = deadline(3, '2030-11-20T12:00:00+01:00', { moodle_open: true });
  const past = deadline(4, '2030-11-19T12:00:00+01:00');
  const done = deadline(5, '2030-11-29T12:00:00+01:00', { done: true });
  const hidden = deadline(6, '2030-11-30T12:00:00+01:00', { hidden: true });

  it('keeps overdue and coming deadlines open, soonest first', () => {
    const { open, closed } = splitDeadlines([later, done, missed, hidden, past, soon], NOW);
    expect(open.map((d) => d.id)).toEqual([3, 1, 2]);
    expect(closed.map((d) => d.id)).toEqual([6, 5, 4]);
  });

  it('leaves a deadline in place that was just ticked or hidden', () => {
    const { open } = splitDeadlines([done, hidden, soon], NOW, new Set([5, 6]));
    expect(open.map((d) => d.id)).toEqual([1, 5, 6]);
  });

  it('leaves an overdue deadline in place when it was just ticked', () => {
    const ticked = { ...missed, done: true };
    expect(splitDeadlines([ticked], NOW, new Set([3])).open).toHaveLength(1);
    expect(splitDeadlines([ticked], NOW).open).toHaveLength(0);
  });
});
