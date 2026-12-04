import type { CourseDetail, CourseSection, CourseSummary, Deadline, HubEvent } from './api/types';
import { isOverdue, MODULE_LABEL } from './deadlines';
import { formatEcts, formatNumber } from './grades';
import { toMs, type Instant } from './time';

type Facts = Pick<CourseSummary, 'course_type' | 'lva_nr' | 'term' | 'ects'> &
  Partial<Pick<CourseDetail, 'hours_per_week'>>;

/** "VO · LVA 999.001 · 2030W · 3 ECTS · 2 hours per week" */
export function courseFacts(course: Facts): string {
  const hours = course.hours_per_week ?? null;
  return [
    course.course_type,
    course.lva_nr && `LVA ${course.lva_nr}`,
    course.term,
    course.ects === null ? null : formatEcts(course.ects),
    hours === null ? null : `${formatNumber(hours)} ${hours === 1 ? 'hour' : 'hours'} per week`,
  ]
    .filter(Boolean)
    .join(' · ');
}

const ACTIVITY_LABEL = new Map([
  ['resource', 'File'],
  ['folder', 'Folder'],
  ['url', 'Link'],
  ['page', 'Page'],
  ['book', 'Book'],
  ['label', 'Text'],
  ['choice', 'Choice'],
  ['feedback', 'Feedback'],
  ['glossary', 'Glossary'],
  ['wiki', 'Wiki'],
  ['data', 'Database'],
  ['lti', 'External tool'],
  ['zoom', 'Zoom meeting'],
  ['opencast', 'Opencast videos'],
  ...Object.entries(MODULE_LABEL),
]);

/** Unknown Moodle modules keep their own name, so nothing is mislabelled. */
export function activityLabel(module: string): string {
  const known = ACTIVITY_LABEL.get(module);
  return known ?? module.charAt(0).toLocaleUpperCase('de-AT') + module.slice(1);
}

/** Sections that contain something. Moodle courses are full of empty ones. */
export function filledSections(sections: readonly CourseSection[]): CourseSection[] {
  return sections.filter((section) => section.activities.length > 0);
}

export function countNew(sections: readonly CourseSection[]): number {
  return sections.reduce((sum, s) => sum + s.activities.filter((a) => a.is_new).length, 0);
}

/** Upcoming and running dates soonest first, past ones latest first. */
export function splitEvents(
  events: readonly HubEvent[],
  now: Instant,
): { upcoming: HubEvent[]; past: HubEvent[] } {
  const isPast = (event: HubEvent): boolean => toMs(event.end) <= toMs(now);
  const sorted = [...events].sort((a, b) => toMs(a.start) - toMs(b.start) || a.id - b.id);
  return {
    upcoming: sorted.filter((event) => !isPast(event)),
    past: sorted.filter(isPast).reverse(),
  };
}

/** What still needs attention, and the rest. Just toggled deadlines stay where they are. */
export function splitDeadlines(
  deadlines: readonly Deadline[],
  now: Instant,
  inPlace: ReadonlySet<number> = new Set(),
): { open: Deadline[]; closed: Deadline[] } {
  const isOpen = (deadline: Deadline): boolean => {
    if ((deadline.done || deadline.hidden) && !inPlace.has(deadline.id)) return false;
    return toMs(deadline.due) >= toMs(now) || isOverdue({ ...deadline, done: false }, now);
  };
  const sorted = [...deadlines].sort((a, b) => toMs(a.due) - toMs(b.due) || a.id - b.id);
  return {
    open: sorted.filter(isOpen),
    closed: sorted.filter((deadline) => !isOpen(deadline)).reverse(),
  };
}
