import type { Deadline, DeadlineModule, DeadlinePatch } from './api/types';
import { dateKey, daysBetween, toMs, type Instant } from './time';

export type Urgency =
  'overdue' | 'today' | 'tomorrow' | 'week' | 'later' | 'past' | 'done' | 'hidden';

export const URGENCY_ORDER: readonly Urgency[] = [
  'overdue',
  'today',
  'tomorrow',
  'week',
  'later',
  'past',
  'done',
  'hidden',
];

export const URGENCY_LABEL: Record<Urgency, string> = {
  overdue: 'Overdue',
  today: 'Due today',
  tomorrow: 'Due tomorrow',
  week: 'Next 7 days',
  later: 'Later',
  past: 'Past',
  done: 'Done',
  hidden: 'Hidden',
};

export const MODULE_LABEL: Record<DeadlineModule, string> = {
  assign: 'Assignment',
  quiz: 'Quiz',
  checkmark: 'Checkmark',
  lesson: 'Lesson',
  workshop: 'Workshop',
  forum: 'Forum',
  other: 'Other',
};

export function moduleLabel(module: string): string {
  return (MODULE_LABEL as Record<string, string>)[module] ?? MODULE_LABEL.other;
}

/** Moodle no longer lists it. Whether it was submitted or closed is not known. */
export const CLOSED_NOTE = 'No longer open in Moodle (submitted or closed)';

export function moodleNote(deadline: Deadline): string | null {
  return deadline.moodle_open === false ? CLOSED_NOTE : null;
}

/**
 * Overdue means past and still open in Moodle. A past calendar entry, or one that Moodle no longer
 * lists, is only past. The clock moves on after the API answered, so `overdue` is not enough.
 */
export function isOverdue(deadline: Deadline, now: Instant): boolean {
  if (deadline.done) return false;
  return deadline.overdue || (deadline.moodle_open === true && isPast(deadline, now));
}

function isPast(deadline: Deadline, now: Instant): boolean {
  return toMs(deadline.due) < toMs(now);
}

/** By due date and Moodle state only, ignoring the done and hidden flags. */
export function dueUrgency(deadline: Deadline, now: Instant): Urgency {
  if (isOverdue({ ...deadline, done: false }, now)) return 'overdue';
  if (isPast(deadline, now)) return 'past';
  const due = dateKey(deadline.due);
  if (!due) return 'later';
  const days = daysBetween(dateKey(now), due);
  if (days <= 0) return 'today';
  if (days === 1) return 'tomorrow';
  return days <= 7 ? 'week' : 'later';
}

export function urgencyOf(
  deadline: Deadline,
  now: Instant,
  inPlace: ReadonlySet<number> = new Set(),
): Urgency {
  // Just toggled: leave it where the user clicked, so the toggle can be reversed.
  if (inPlace.has(deadline.id)) return dueUrgency(deadline, now);
  if (deadline.hidden) return 'hidden';
  if (deadline.done) return 'done';
  return dueUrgency(deadline, now);
}

export interface DeadlineGroup {
  urgency: Urgency;
  label: string;
  items: Deadline[];
}

export function groupByUrgency(
  deadlines: readonly Deadline[],
  now: Instant,
  inPlace: ReadonlySet<number> = new Set(),
): DeadlineGroup[] {
  const buckets = new Map<Urgency, Deadline[]>();
  for (const deadline of deadlines) {
    const urgency = urgencyOf(deadline, now, inPlace);
    const bucket = buckets.get(urgency);
    if (bucket) bucket.push(deadline);
    else buckets.set(urgency, [deadline]);
  }
  return URGENCY_ORDER.flatMap((urgency) => {
    const items = buckets.get(urgency);
    if (!items) return [];
    items.sort((a, b) => toMs(a.due) - toMs(b.due) || a.id - b.id);
    return [{ urgency, label: URGENCY_LABEL[urgency], items }];
  });
}

export interface DeadlineFilter {
  course: string;
  module: string;
  text: string;
  showDone: boolean;
  showHidden: boolean;
}

export const NO_FILTER: DeadlineFilter = {
  course: '',
  module: '',
  text: '',
  showDone: false,
  showHidden: false,
};

export const NO_COURSE = 'No course';

export function courseOf(deadline: Deadline): string {
  return deadline.course_name ?? NO_COURSE;
}

export function filterDeadlines(
  deadlines: readonly Deadline[],
  filter: DeadlineFilter,
  inPlace: ReadonlySet<number> = new Set(),
): Deadline[] {
  const needle = filter.text.trim().toLocaleLowerCase('de-AT');
  return deadlines.filter((d) => {
    if (!inPlace.has(d.id)) {
      if (d.done && !filter.showDone) return false;
      if (d.hidden && !filter.showHidden) return false;
    }
    if (filter.course && courseOf(d) !== filter.course) return false;
    if (filter.module && d.module !== filter.module) return false;
    if (!needle) return true;
    const haystack = [d.title, d.course_name ?? '', ...d.lva_nrs].join(' ');
    return haystack.toLocaleLowerCase('de-AT').includes(needle);
  });
}

export function courseOptions(deadlines: readonly Deadline[]): string[] {
  return [...new Set(deadlines.map(courseOf))].sort((a, b) => a.localeCompare(b, 'de-AT'));
}

export function moduleOptions(deadlines: readonly Deadline[]): DeadlineModule[] {
  return [...new Set(deadlines.map((d) => d.module))].sort((a, b) =>
    moduleLabel(a).localeCompare(moduleLabel(b)),
  );
}

/** A change the user made that the server has not confirmed yet. */
export interface PendingPatch {
  key: number;
  id: number;
  patch: DeadlinePatch;
}

/**
 * The server's list with unconfirmed changes applied on top. The server data itself is never
 * edited optimistically, so dropping a pending patch is the rollback.
 */
export function overlayPatches(
  deadlines: readonly Deadline[],
  pending: readonly PendingPatch[],
): Deadline[] {
  return deadlines.map((deadline) =>
    pending
      .filter((p) => p.id === deadline.id)
      .reduce<Deadline>((acc, p) => ({ ...acc, ...p.patch }), deadline),
  );
}

export function replaceDeadline(deadlines: readonly Deadline[], updated: Deadline): Deadline[] {
  return deadlines.map((d) => (d.id === updated.id ? updated : d));
}
