import type { StudySession, Timer } from './api/types';
import { HOUR, MINUTE, toMs, type Instant } from './time';

/** The backend cuts a session that runs longer to this length when it is stopped. */
export const MAX_SESSION_MS = 12 * HOUR;

const pad = (n: number): string => String(n).padStart(2, '0');

/** Time since the start; 0 for an unknown start or one in the future. */
export function elapsedMs(startedAt: string, now: Instant): number {
  const ms = toMs(now) - toMs(startedAt);
  return Number.isFinite(ms) && ms > 0 ? ms : 0;
}

/** Like a stopwatch: "0:05", "12:05", "1:02:09". */
export function formatClock(ms: number): string {
  const total = Math.floor((Number.isFinite(ms) && ms > 0 ? ms : 0) / 1000);
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor(total / 60) % 60;
  const seconds = total % 60;
  return hours > 0 ? `${hours}:${pad(minutes)}:${pad(seconds)}` : `${minutes}:${pad(seconds)}`;
}

/** "0 min", "25 min", "1 h", "1 h 05 min" */
export function formatMinutes(minutes: number): string {
  if (!Number.isFinite(minutes) || minutes <= 0) return '0 min';
  const whole = Math.round(minutes);
  const hours = Math.floor(whole / 60);
  const rest = whole % 60;
  if (hours === 0) return `${rest} min`;
  return rest ? `${hours} h ${pad(rest)} min` : `${hours} h`;
}

/** A stopped session shorter than one minute counts as 0 minutes, which is said as such. */
export function sessionLength(session: Pick<StudySession, 'ended_at' | 'minutes'>): string {
  if (session.ended_at !== null && session.minutes === 0) return 'under 1 min';
  return formatMinutes(session.minutes);
}

export function sessionTitle(session: Pick<StudySession, 'course_key' | 'course_title'>): string {
  return session.course_title?.trim() || session.course_key || 'No course';
}

export interface Bar {
  minutes: number;
  /** Length relative to the longest bar, 0 to 100. */
  share: number;
}

function shares<T extends { minutes: number }>(rows: readonly T[]): (T & Bar)[] {
  const valid = (m: number): number => (Number.isFinite(m) && m > 0 ? m : 0);
  const longest = Math.max(0, ...rows.map((row) => valid(row.minutes)));
  return rows.map((row) => ({
    ...row,
    minutes: valid(row.minutes),
    share: longest > 0 ? (valid(row.minutes) / longest) * 100 : 0,
  }));
}

export function dayBars(week: Timer['week']): (Timer['week'][number] & Bar)[] {
  return shares(week);
}

export function courseBars(byCourse: Timer['by_course']): (Timer['by_course'][number] & Bar)[] {
  return shares(byCourse.filter((row) => Number.isFinite(row.minutes) && row.minutes > 0));
}

export function totalMinutes(rows: readonly { minutes: number }[]): number {
  return rows.reduce((sum, row) => sum + (Number.isFinite(row.minutes) ? row.minutes : 0), 0);
}

// -- pomodoro: only in this browser -------------------------------------------------------------

export interface PomodoroSettings {
  /** Minutes. */
  focus: number;
  /** Minutes. */
  rest: number;
  sound: boolean;
}

export const POMODORO_DEFAULTS: PomodoroSettings = { focus: 25, rest: 5, sound: false };
export const FOCUS_RANGE = [1, 180] as const;
export const REST_RANGE = [1, 60] as const;

/** A whole number of minutes within the range, or null when it is not a number. */
export function clampMinutes(value: unknown, [min, max]: readonly [number, number]): number | null {
  const number = typeof value === 'string' && value.trim() !== '' ? Number(value) : value;
  if (typeof number !== 'number' || !Number.isFinite(number)) return null;
  return Math.min(max, Math.max(min, Math.round(number)));
}

export interface StoredPomodoro {
  settings: PomodoroSettings;
  /** When the running pomodoro started (milliseconds), or null. */
  startedAt: number | null;
}

/** Whatever is stored, the result is valid. */
export function parsePomodoro(stored: string | null): StoredPomodoro {
  let value: unknown;
  try {
    value = stored ? JSON.parse(stored) : null;
  } catch {
    value = null;
  }
  const record =
    typeof value === 'object' && value !== null ? (value as Record<string, unknown>) : {};
  const startedAt = record['startedAt'];
  return {
    settings: {
      focus: clampMinutes(record['focus'], FOCUS_RANGE) ?? POMODORO_DEFAULTS.focus,
      rest: clampMinutes(record['rest'], REST_RANGE) ?? POMODORO_DEFAULTS.rest,
      sound: record['sound'] === true,
    },
    startedAt:
      typeof startedAt === 'number' && Number.isFinite(startedAt) && startedAt > 0
        ? startedAt
        : null,
  };
}

export function serializePomodoro({ settings, startedAt }: StoredPomodoro): string {
  return JSON.stringify({ ...settings, startedAt });
}

export type PomodoroPhase = 'focus' | 'break';

export interface PomodoroState {
  phase: PomodoroPhase;
  /** 1 for the first focus and the break after it. */
  round: number;
  remainingMs: number;
}

/** Focus and break follow each other from the start on, for as long as it runs. */
export function pomodoroAt(
  startedAt: number,
  settings: Pick<PomodoroSettings, 'focus' | 'rest'>,
  now: number,
): PomodoroState {
  const focus = settings.focus * MINUTE;
  const cycle = focus + settings.rest * MINUTE;
  const since = Math.max(0, now - startedAt);
  const round = Math.floor(since / cycle) + 1;
  const position = since % cycle;
  return position < focus
    ? { phase: 'focus', round, remainingMs: focus - position }
    : { phase: 'break', round, remainingMs: cycle - position };
}
