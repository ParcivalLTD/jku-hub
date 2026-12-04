import { describe, expect, it } from 'vitest';
import type { CurriculumModule, Grade } from './api/types';
import {
  averageBasis,
  courseCounts,
  courseStatusLabel,
  ectsOf,
  formatAverage,
  formatNumber,
  gradeNotes,
  gradeText,
  groupByTerm,
  isComplete,
  percent,
  sortTermAverages,
  steopText,
  UNOFFICIAL,
} from './grades';

function grade(id: number, extra: Partial<Grade> = {}): Grade {
  return {
    id,
    title: `Course ${id}`,
    course_type: 'VL',
    lva_nr: '999.001',
    term: '2030W',
    course_key: null,
    grade: 'Gut',
    grade_short: '2',
    numeric: true,
    positive: true,
    counts_for_average: true,
    ects: 3,
    graded_on: '2030-11-02',
    recognised: false,
    module: null,
    first_seen_at: '2030-11-03T10:00:00+01:00',
    ...extra,
  };
}

function module(extra: Partial<CurriculumModule> = {}): CurriculumModule {
  return { name: 'Module', ects_required: 12, ects_done: 6, courses: [], ...extra };
}

const course = (status: CurriculumModule['courses'][number]['status']) => ({
  title: 'Course',
  course_type: null,
  ects: 3,
  status,
  course_key: null,
});

describe('numbers', () => {
  it.each([
    [4.5, '4.5'],
    [12, '12'],
    [0, '0'],
    [0.1 + 0.2, '0.3'],
    [1.005, '1'],
    [Number.NaN, '?'],
  ])('formats %d as %s', (value, text) => {
    expect(formatNumber(value)).toBe(text);
  });

  it('always shows an average with two decimals', () => {
    expect(formatAverage({ value: 2, ects: 3, count: 1 })).toBe('2.00');
    expect(formatAverage({ value: 1.666, ects: 3, count: 1 })).toBe('1.67');
  });

  it('has no average without grades', () => {
    expect(formatAverage({ value: null, ects: 0, count: 0 })).toBeNull();
  });

  it('says what an average is based on', () => {
    expect(averageBasis({ value: 1, ects: 4.5, count: 1 })).toBe('1 grade, 4.5 ECTS');
    expect(averageBasis({ value: 1, ects: 12, count: 4 })).toBe('4 grades, 12 ECTS');
  });

  it('labels the calculations as unofficial', () => {
    expect(UNOFFICIAL).toMatch(/unofficial/i);
    expect(UNOFFICIAL).toContain('JKU Hub');
  });
});

describe('groupByTerm', () => {
  it('groups by term, newest first, and keeps the order within a term', () => {
    const groups = groupByTerm([
      grade(1, { term: '2030S' }),
      grade(2, { term: '2030W' }),
      grade(3, { term: '2030S' }),
      grade(4, { term: '2029W' }),
    ]);
    expect(groups.map((g) => [g.term, g.grades.map((x) => x.id)])).toEqual([
      ['2030W', [2]],
      ['2030S', [1, 3]],
      ['2029W', [4]],
    ]);
  });

  it('puts grades without a term last', () => {
    const groups = groupByTerm([grade(1, { term: null }), grade(2, { term: '2020W' })]);
    expect(groups.map((g) => g.term)).toEqual(['2020W', null]);
  });

  it('loses no grade', () => {
    const grades = ['2030W', null, 'x', '2030W', '2029S'].map((term, i) => grade(i, { term }));
    expect(groupByTerm(grades).flatMap((g) => g.grades)).toHaveLength(grades.length);
  });
});

describe('sortTermAverages', () => {
  it('sorts newest first without touching the input', () => {
    const average = { value: 2, ects: 3, count: 1 };
    const input = [
      { term: '2029W', average },
      { term: '2030W', average },
    ];
    expect(sortTermAverages(input).map((t) => t.term)).toEqual(['2030W', '2029W']);
    expect(input[0]?.term).toBe('2029W');
  });
});

describe('gradeText', () => {
  it('adds the short form', () => {
    expect(gradeText({ grade: 'Sehr gut', grade_short: '1' })).toBe('Sehr gut (1)');
  });

  it('does not repeat itself', () => {
    expect(gradeText({ grade: 'MET', grade_short: 'met' })).toBe('MET');
    expect(gradeText({ grade: 'Gut', grade_short: null })).toBe('Gut');
    expect(gradeText({ grade: ' ', grade_short: '2' })).toBe('2');
  });
});

describe('gradeNotes', () => {
  it('has nothing to say about an ordinary grade', () => {
    expect(gradeNotes(grade(1))).toEqual([]);
  });

  it('marks a grade that does not count', () => {
    expect(gradeNotes(grade(1, { counts_for_average: false }))).toEqual(['Not in the average']);
  });

  it('marks negative and recognised grades', () => {
    expect(gradeNotes(grade(1, { positive: false }))).toEqual(['Negative']);
    expect(gradeNotes(grade(1, { recognised: true, counts_for_average: false }))).toEqual([
      'Not in the average',
      'Recognised',
    ]);
  });
});

describe('progress', () => {
  it.each([
    [0, 180, 0],
    [45, 180, 25],
    [180, 180, 100],
    [190, 180, 100],
    [-1, 180, 0],
  ])('%d of %d ECTS is %d percent', (done, total, expected) => {
    expect(percent(done, total)).toBe(expected);
  });

  it('has no percentage without a meaningful total', () => {
    expect(percent(10, null)).toBeNull();
    expect(percent(10, 0)).toBeNull();
    expect(percent(Number.NaN, 10)).toBeNull();
  });

  it('writes done and required ECTS', () => {
    expect(ectsOf(4.5, 12)).toBe('4.5 of 12 ECTS');
    expect(ectsOf(190, 180)).toBe('190 of 180 ECTS');
    expect(ectsOf(96, null)).toBe('96 ECTS');
  });

  it('counts courses by state and leaves out empty states', () => {
    const courses = [course('open'), course('done'), course('done'), course('open')];
    expect(courseCounts(module({ courses }))).toBe('2 done, 2 open');
    expect(courseCounts(module({ courses: [...courses, course('current')] }))).toBe(
      '2 done, 1 current, 2 open',
    );
    expect(courseCounts(module())).toBe('');
    const odd = course('paused' as 'open');
    expect(courseCounts(module({ courses: [odd, course('done')] }))).toBe('1 done, 1 unknown');
  });

  it('is complete only from the required ECTS on', () => {
    expect(isComplete(module({ ects_done: 11.5 }))).toBe(false);
    expect(isComplete(module({ ects_done: 12 }))).toBe(true);
    expect(isComplete(module({ ects_done: 15 }))).toBe(true);
    expect(isComplete(module({ ects_required: 0, ects_done: 0 }))).toBe(false);
  });

  it('labels the states, also unknown ones', () => {
    expect(courseStatusLabel('done')).toBe('Done');
    expect(courseStatusLabel('current')).toBe('Current');
    expect(courseStatusLabel('open')).toBe('Open');
    expect(courseStatusLabel('???')).toBe('Unknown');
  });
});

describe('steopText', () => {
  it.each([
    [{ state: 'COMPLETED', done: 30, required: 30 }, 'COMPLETED · 30 of 30 ECTS'],
    [{ state: null, done: 4.5, required: 9 }, '4.5 of 9 ECTS'],
    [{ state: 'OPEN', done: 3, required: null }, 'OPEN · 3 ECTS done'],
    [{ state: 'OPEN', done: null, required: 9 }, 'OPEN · 9 ECTS required'],
    [{ state: 'OPEN', done: null, required: null }, 'OPEN'],
    [{ state: null, done: null, required: null }, 'State not known'],
  ])('%j reads %s', (steop, text) => {
    expect(steopText(steop)).toBe(text);
  });
});
