import type { PlanCourse, PlanModule, Planner } from './api/types';
import { formatEcts, formatNumber } from './grades';
import { compareTerms, isTerm, termName } from './terms';

/** Planning only writes to JKU Hub's own database; this is said wherever a plan is made. */
export const LOCAL_PLAN = 'Local plan, nothing is sent to JKU.';
/** Nothing tells JKU Hub when a course is offered. */
export const OFFER_UNKNOWN = 'Whether a course is offered in a term is not known.';
/** Prerequisites are shown as the Studienhandbuch writes them and never judged. */
export const NOT_CHECKED = 'Not checked by JKU Hub';

/** A curriculum course is the same course in every module that lists it. */
export function courseId(course: Pick<PlanCourse, 'title' | 'course_type'>): string {
  return `${course.course_type ?? ''}\u0000${course.title}`;
}

export interface PlanEntry {
  id: number;
  term: string;
  course: PlanCourse;
  /** The first module that lists the course. */
  module: string;
}

/** Every planned course once, also where two modules list the same course. */
export function planEntries(planner: Pick<Planner, 'modules'>): PlanEntry[] {
  const seen = new Set<number>();
  const entries: PlanEntry[] = [];
  for (const module of planner.modules) {
    for (const course of module.courses) {
      const { plan_id: id, planned_term: term } = course;
      if (id === null || term === null || seen.has(id)) continue;
      seen.add(id);
      entries.push({ id, term, course, module: module.name });
    }
  }
  return entries;
}

/**
 * Plan entries by course. A course listed in two modules carries its plan in one of them only,
 * so the other listing finds it here.
 */
export function planIndex(entries: readonly PlanEntry[]): Map<string, PlanEntry> {
  return new Map(entries.map((entry) => [courseId(entry.course), entry]));
}

/** What can be done with a course of the curriculum. */
export type RowState =
  | { kind: 'done' | 'current' }
  | { kind: 'planned'; entry: PlanEntry }
  | { kind: 'open' }
  | { kind: 'unknown' };

export function rowState(course: PlanCourse, index: ReadonlyMap<string, PlanEntry>): RowState {
  if (course.status === 'done' || course.status === 'current') return { kind: course.status };
  const entry = index.get(courseId(course));
  if (entry) return { kind: 'planned', entry };
  return course.status === 'open' ? { kind: 'open' } : { kind: 'unknown' };
}

export interface TermPlan {
  term: string;
  /** "Summer term 2031", or empty for a term in an unknown format. */
  name: string;
  /** As the API sums them up; the entries' own sum where the API lists no sum. */
  ects: number;
  entries: PlanEntry[];
  /** Before the current term: such a plan can only be moved or removed. */
  past: boolean;
  /** One of the terms a course can be planned for. */
  plannable: boolean;
}

/** Oldest first; unknown formats last. */
function oldestFirst(a: string, b: string): number {
  if (isTerm(a) && isTerm(b)) return compareTerms(b, a);
  return compareTerms(a, b);
}

/** The plannable terms and every other term that holds a plan, in time order. */
export function planByTerm(planner: Planner, entries: readonly PlanEntry[]): TermPlan[] {
  const sums = new Map(planner.by_term.map((row) => [row.term, row.ects]));
  const terms = [
    ...new Set([...planner.terms, ...sums.keys(), ...entries.map((entry) => entry.term)]),
  ].sort(oldestFirst);
  return terms.map((term) => {
    const own = entries.filter((entry) => entry.term === term);
    const counted = sums.get(term);
    return {
      term,
      name: termName(term),
      ects: counted ?? own.reduce((sum, entry) => sum + entry.course.ects, 0),
      entries: own,
      past:
        isTerm(term) &&
        isTerm(planner.current_term) &&
        compareTerms(term, planner.current_term) > 0,
      plannable: planner.terms.includes(term),
    };
  });
}

export function totalPlanned(planner: Pick<Planner, 'by_term'>): number {
  return planner.by_term.reduce((sum, row) => sum + (Number.isFinite(row.ects) ? row.ects : 0), 0);
}

/** "4.5 done · 6 planned · 24 ECTS required" */
export function moduleEcts(
  module: Pick<PlanModule, 'ects_done' | 'ects_planned' | 'ects_required'>,
) {
  return [
    `${formatNumber(module.ects_done)} done`,
    `${formatNumber(module.ects_planned)} planned`,
    `${formatEcts(module.ects_required)} required`,
  ].join(' · ');
}

/** Widths of the done and the planned part of a bar, in percent, together at most 100. */
export function planShares(
  module: Pick<PlanModule, 'ects_done' | 'ects_planned' | 'ects_required'>,
): { done: number; planned: number } | null {
  const { ects_done: done, ects_planned: planned, ects_required: required } = module;
  if (!Number.isFinite(required) || required <= 0) return null;
  const part = (value: number): number =>
    Number.isFinite(value) ? Math.max(0, (value / required) * 100) : 0;
  const doneShare = Math.min(100, part(done));
  return { done: doneShare, planned: Math.min(100 - doneShare, part(planned)) };
}

export interface TermChoice {
  term: string;
  name: string;
  /** ECTS planned in that term so far. */
  ects: number;
  /** The course is planned for this term already. */
  current: boolean;
}

/** The terms a course can be planned for or moved to. */
export function termChoices(planner: Planner, currentTerm: string | null): TermChoice[] {
  const sums = new Map(planner.by_term.map((row) => [row.term, row.ects]));
  return planner.terms.map((term) => ({
    term,
    name: termName(term),
    ects: sums.get(term) ?? 0,
    current: term === currentTerm,
  }));
}

/** "Erfundene Algorithmen VO" */
export function courseLabel(course: Pick<PlanCourse, 'title' | 'course_type'>): string {
  return course.course_type ? `${course.title} ${course.course_type}` : course.title;
}
