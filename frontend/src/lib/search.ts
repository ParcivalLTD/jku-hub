import type { SearchHit, SearchKind } from './api/types';
import { courseParam, externalUrl } from './links';

/** The API answers shorter queries with nothing. */
export const MIN_QUERY = 2;
export const MAX_QUERY = 100;
export const DEBOUNCE_MS = 200;

/** What is sent, or nothing when it is too short to search for. */
export function normalizeQuery(text: string): string {
  const query = text.replace(/\s+/g, ' ').trim().slice(0, MAX_QUERY).trim();
  return query.length < MIN_QUERY ? '' : query;
}

/** In the order shown. A course has dozens of dates, so they come last. */
const KIND_LABEL: Record<SearchKind, string> = {
  course: 'Courses',
  deadline: 'Deadlines',
  exam: 'Exams',
  grade: 'Grades',
  activity: 'Moodle activities',
  event: 'Timetable',
};
const KIND_ORDER = Object.keys(KIND_LABEL);

export type HitTarget =
  | { type: 'course'; param: string }
  | { type: 'week' | 'deadlines' | 'exams' | 'grades' }
  | { type: 'external'; url: string };

/** Where a hit leads; null when nothing can be opened. */
export function hitTarget(hit: SearchHit): HitTarget | null {
  const param = courseParam(hit.course_key);
  const url = externalUrl(hit.url);
  const course: HitTarget | null = param ? { type: 'course', param } : null;
  const external: HitTarget | null = url ? { type: 'external', url } : null;
  switch (hit.kind) {
    case 'event':
      return course ?? { type: 'week' };
    case 'deadline':
      // The course page has the deadline and its buttons; Moodle is one click from there.
      return course ?? { type: 'deadlines' };
    case 'exam':
      return course ?? { type: 'exams' };
    case 'grade':
      return { type: 'grades' };
    case 'activity':
      return external ?? course;
    case 'course':
    default:
      return course ?? external;
  }
}

export interface FoundHit {
  hit: SearchHit;
  /** Position in the flat list that the arrow keys walk through. */
  index: number;
  target: HitTarget | null;
}

export interface HitGroup {
  kind: string;
  label: string;
  hits: FoundHit[];
}

export function groupHits(hits: readonly SearchHit[]): HitGroup[] {
  const rank = (kind: string): number => {
    const index = KIND_ORDER.indexOf(kind);
    return index === -1 ? KIND_ORDER.length : index;
  };
  const kinds = [...new Set<string>(hits.map((hit) => hit.kind))];
  let index = 0;
  return kinds
    .sort((a, b) => rank(a) - rank(b))
    .map((kind) => ({
      kind,
      label: (KIND_LABEL as Record<string, string>)[kind] ?? 'Other',
      hits: hits
        .filter((hit) => hit.kind === kind)
        .map((hit) => ({ hit, index: index++, target: hitTarget(hit) })),
    }));
}

/** The next option for an arrow key. -1 is the text field itself, so the keys wrap through it. */
export function moveActive(active: number, count: number, direction: 1 | -1): number {
  if (count === 0) return -1;
  const next = active + direction;
  if (next >= count) return -1;
  return next < -1 ? count - 1 : next;
}

export function resultText(count: number): string {
  if (count === 0) return 'No results';
  return count === 1 ? '1 result' : `${count} results`;
}
