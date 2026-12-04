import type { Exam } from './api/types';
import {
  DAY,
  formatDateTime,
  formatMoment,
  formatRange,
  hasBegun,
  hasPassed,
  toMs,
  type Instant,
} from './time';

export type RegistrationLevel = 'yes' | 'no' | 'unknown';

export interface Registration {
  level: RegistrationLevel;
  text: string;
}

/** Anything that is not a clear yes or no is said to be unknown, with myJKU's own word for it. */
export function registrationOf(
  exam: Pick<Exam, 'registered' | 'registration_state'>,
): Registration {
  if (exam.registered === true) return { level: 'yes', text: 'Registered' };
  if (exam.registered === false) return { level: 'no', text: 'Not registered' };
  const raw = exam.registration_state?.trim();
  return { level: 'unknown', text: `Registration state unknown${raw ? ` (${raw})` : ''}` };
}

export type WindowPhase = 'before' | 'open' | 'closed' | 'unknown';

export interface RegistrationWindow {
  phase: WindowPhase;
  text: string;
  /** Not closed, ends within two days, and JKU Hub does not know of a registration. */
  urgent: boolean;
}

type WindowFields = Pick<Exam, 'registration_begin' | 'registration_end' | 'registered'>;

export function registrationWindow(
  exam: WindowFields,
  now: Instant,
  todayKey: string,
): RegistrationWindow {
  const { registration_begin: begin, registration_end: end } = exam;
  const from = begin ? formatMoment(begin, todayKey) : null;
  const to = end ? formatMoment(end, todayKey) : null;

  if (end && hasPassed(end, now)) {
    return { phase: 'closed', text: `Registration closed on ${to}`, urgent: false };
  }
  if (begin && !hasBegun(begin, now)) {
    const text = to ? `Registration from ${from} to ${to}` : `Registration opens on ${from}`;
    return { phase: 'before', text, urgent: false };
  }
  if (end) {
    const urgent = exam.registered !== true && toMs(end) - toMs(now) <= 2 * DAY;
    // Without a begin it is not known whether the window is open yet.
    return begin
      ? { phase: 'open', text: `Registration open until ${to}`, urgent }
      : { phase: 'unknown', text: `Registration ends on ${to}`, urgent };
  }
  if (begin) {
    const text = `Registration open since ${from}, end not known`;
    return { phase: 'open', text, urgent: false };
  }
  return { phase: 'unknown', text: 'Registration window not known', urgent: false };
}

/** null: nothing to say. */
export function unregisterNote(
  exam: Pick<Exam, 'unregister_deadline' | 'registered'>,
  now: Instant,
  todayKey: string,
): string | null {
  const deadline = exam.unregister_deadline;
  if (!deadline) return exam.registered === true ? 'Unregister deadline not known' : null;
  const when = formatMoment(deadline, todayKey);
  return hasPassed(deadline, now)
    ? `Unregistering was possible until ${when}`
    : `Unregister until ${when}`;
}

export interface Seats {
  text: string;
  full: boolean;
}

export function seatsOf(exam: Pick<Exam, 'registrations' | 'max_registrations'>): Seats {
  const { registrations: taken, max_registrations: max } = exam;
  if (taken !== null && max !== null) {
    const full = max > 0 && taken >= max;
    return { text: `${taken} of ${max} seats taken${full ? ' (full)' : ''}`, full };
  }
  if (taken !== null) return { text: `${taken} registered, limit not known`, full: false };
  if (max !== null) return { text: `${max} seats`, full: false };
  return { text: 'Seats not known', full: false };
}

/** "Fri 27 Nov, 10:15–11:45", or only the start when the end is not known. */
export function examTime(exam: Pick<Exam, 'start' | 'end'>, todayKey?: string): string {
  return exam.end
    ? formatRange(exam.start, exam.end, todayKey)
    : formatDateTime(exam.start, todayKey);
}

/** "VO · LVA 999.001 · 2030W · written" */
export function examMeta(exam: Pick<Exam, 'course_type' | 'lva_nr' | 'term' | 'mode'>): string {
  return [exam.course_type, exam.lva_nr && `LVA ${exam.lva_nr}`, exam.term, exam.mode]
    .filter(Boolean)
    .join(' · ');
}

export function isOver(exam: Pick<Exam, 'start' | 'end'>, now: Instant): boolean {
  return hasPassed(exam.end ?? exam.start, now);
}

/** The exams of `all` that are over and not listed as upcoming, latest first. */
export function pastExams(all: readonly Exam[], upcoming: readonly Exam[], now: Instant): Exam[] {
  const listed = new Set(upcoming.map((exam) => exam.id));
  return all
    .filter((exam) => !listed.has(exam.id) && isOver(exam, now))
    .sort((a, b) => toMs(b.start) - toMs(a.start) || b.id - a.id);
}

/** Coming and running exams soonest first, past ones latest first. */
export function splitExams(
  exams: readonly Exam[],
  now: Instant,
): { upcoming: Exam[]; past: Exam[] } {
  return {
    upcoming: exams
      .filter((exam) => !isOver(exam, now))
      .sort((a, b) => toMs(a.start) - toMs(b.start) || a.id - b.id),
    past: pastExams(exams, [], now),
  };
}
