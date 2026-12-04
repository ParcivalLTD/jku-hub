import { describe, expect, it } from 'vitest';
import type { PlanCourse, Planner } from './api/types';
import {
  courseId,
  courseLabel,
  moduleEcts,
  planByTerm,
  planEntries,
  planIndex,
  planShares,
  rowState,
  termChoices,
  totalPlanned,
} from './planner';

function course(title: string, extra: Partial<PlanCourse> = {}): PlanCourse {
  return {
    title,
    course_type: 'VL',
    ects: 3,
    page_id: null,
    status: 'open',
    course_key: null,
    planned_term: null,
    plan_id: null,
    ...extra,
  };
}

const planned = (title: string, id: number, term: string, extra: Partial<PlanCourse> = {}) =>
  course(title, { plan_id: id, planned_term: term, ...extra });

function planner(extra: Partial<Planner> = {}): Planner {
  return {
    programme: 'Informatik',
    version: '2030W',
    current_term: '2030W',
    terms: ['2030W', '2031S', '2031W'],
    modules: [
      {
        name: 'A',
        ects_required: 12,
        ects_done: 3,
        ects_planned: 9,
        courses: [
          course('Done', { status: 'done' }),
          planned('Netze', 1, '2031S'),
          planned('Verteilt', 2, '2031W', { ects: 6 }),
        ],
      },
      {
        name: 'B',
        ects_required: 6,
        ects_done: 0,
        ects_planned: 0,
        // The same course again: the API plans it once and leaves this listing without the plan.
        courses: [course('Verteilt', { ects: 6 }), course('Verteilt', { course_type: 'UE' })],
      },
    ],
    by_term: [
      { term: '2030W', ects: 0 },
      { term: '2031S', ects: 3 },
      { term: '2031W', ects: 6 },
    ],
    ...extra,
  };
}

describe('planEntries', () => {
  it('lists every planned course once', () => {
    const entries = planEntries(planner());
    expect(entries.map((e) => [e.id, e.term, e.course.title, e.module])).toEqual([
      [1, '2031S', 'Netze', 'A'],
      [2, '2031W', 'Verteilt', 'A'],
    ]);
  });

  it('counts a plan listed twice once', () => {
    const p = planner();
    p.modules[1]?.courses.push(planned('Verteilt', 2, '2031W', { ects: 6 }));
    expect(planEntries(p).map((e) => e.id)).toEqual([1, 2]);
  });

  it('ignores half a plan', () => {
    const p = planner({
      modules: [
        {
          name: 'X',
          ects_required: 1,
          ects_done: 0,
          ects_planned: 0,
          courses: [course('a', { plan_id: 5 }), course('b', { planned_term: '2031S' })],
        },
      ],
    });
    expect(planEntries(p)).toEqual([]);
  });
});

describe('rowState', () => {
  const index = planIndex(planEntries(planner()));

  it('finds the plan of a course from its other listing', () => {
    const state = rowState(course('Verteilt', { ects: 6 }), index);
    expect(state).toMatchObject({ kind: 'planned', entry: { id: 2, term: '2031W' } });
  });

  it('tells courses of another type apart', () => {
    expect(rowState(course('Verteilt', { course_type: 'UE' }), index)).toEqual({ kind: 'open' });
    expect(courseId(course('x', { course_type: null }))).not.toBe(courseId(course('x')));
  });

  it.each(['done', 'current'] as const)('never offers to plan a %s course', (status) => {
    expect(rowState(course('Netze', { status }), index)).toEqual({ kind: status });
  });

  it('does not guess for a status it does not know', () => {
    const odd = course('Odd', { status: 'paused' as PlanCourse['status'] });
    expect(rowState(odd, index)).toEqual({ kind: 'unknown' });
  });
});

describe('planByTerm', () => {
  it('lists the plannable terms in time order with the sums of the API', () => {
    const p = planner();
    const rows = planByTerm(p, planEntries(p));
    expect(rows.map((r) => [r.term, r.ects, r.entries.length, r.past, r.plannable])).toEqual([
      ['2030W', 0, 0, false, true],
      ['2031S', 3, 1, false, true],
      ['2031W', 6, 1, false, true],
    ]);
    expect(rows[1]?.name).toBe('Summer term 2031');
  });

  it('adds a past term that still holds a plan, before the others', () => {
    const p = planner();
    p.modules[0]?.courses.push(planned('Alt', 9, '2029S', { ects: 1.5 }));
    p.by_term.push({ term: '2029S', ects: 1.5 });
    const rows = planByTerm(p, planEntries(p));
    expect(rows[0]).toMatchObject({ term: '2029S', past: true, plannable: false, ects: 1.5 });
  });

  it('sums the entries where the API gives no sum, and puts unknown terms last', () => {
    const p = planner({ by_term: [] });
    p.modules[0]?.courses.push(planned('Seltsam', 7, 'Sonder', { ects: 2 }));
    const rows = planByTerm(p, planEntries(p));
    expect(rows.map((r) => r.term)).toEqual(['2030W', '2031S', '2031W', 'Sonder']);
    expect(rows.find((r) => r.term === '2031W')?.ects).toBe(6);
    expect(rows.at(-1)).toMatchObject({ ects: 2, past: false, name: '' });
  });
});

describe('planShares', () => {
  it('splits the bar into done and planned', () => {
    expect(planShares({ ects_done: 3, ects_planned: 6, ects_required: 12 })).toEqual({
      done: 25,
      planned: 50,
    });
  });

  it('never goes beyond the whole bar', () => {
    expect(planShares({ ects_done: 10, ects_planned: 10, ects_required: 12 })).toEqual({
      done: 10 / 0.12,
      planned: 100 - 10 / 0.12,
    });
    expect(planShares({ ects_done: 20, ects_planned: 3, ects_required: 12 })).toEqual({
      done: 100,
      planned: 0,
    });
  });

  it.each([0, -1, Number.NaN])('draws nothing for %s ECTS required', (required) => {
    expect(planShares({ ects_done: 1, ects_planned: 1, ects_required: required })).toBeNull();
  });

  it('treats broken numbers as nothing', () => {
    expect(planShares({ ects_done: Number.NaN, ects_planned: -3, ects_required: 6 })).toEqual({
      done: 0,
      planned: 0,
    });
  });
});

describe('texts and choices', () => {
  it('says done, planned and required', () => {
    expect(moduleEcts({ ects_done: 4.5, ects_planned: 6, ects_required: 24 })).toBe(
      '4.5 done · 6 planned · 24 ECTS required',
    );
  });

  it('names a course with its type', () => {
    expect(courseLabel(course('Netze'))).toBe('Netze VL');
    expect(courseLabel(course('Netze', { course_type: null }))).toBe('Netze');
  });

  it('offers the plannable terms with what is planned there', () => {
    const choices = termChoices(planner(), '2031S');
    expect(choices.map((c) => [c.term, c.ects, c.current])).toEqual([
      ['2030W', 0, false],
      ['2031S', 3, true],
      ['2031W', 6, false],
    ]);
  });

  it('adds up the plan, ignoring broken numbers', () => {
    expect(totalPlanned(planner())).toBe(9);
    expect(totalPlanned({ by_term: [{ term: 'x', ects: Number.NaN }] })).toBe(0);
  });
});
