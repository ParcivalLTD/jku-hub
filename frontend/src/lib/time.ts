// Every time shown in the app is Europe/Vienna, whatever the browser's own time zone is.
// A "date key" is a calendar day in Vienna, written YYYY-MM-DD.

export const ZONE = 'Europe/Vienna';

export const MINUTE = 60_000;
export const HOUR = 60 * MINUTE;
export const DAY = 24 * HOUR;

const partsFormat = new Intl.DateTimeFormat('en-GB', {
  timeZone: ZONE,
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
  hour: '2-digit',
  minute: '2-digit',
  second: '2-digit',
  hourCycle: 'h23',
});

const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'] as const;
const WEEKDAYS_LONG = [
  'Monday',
  'Tuesday',
  'Wednesday',
  'Thursday',
  'Friday',
  'Saturday',
  'Sunday',
] as const;
const MONTHS = [
  'Jan',
  'Feb',
  'Mar',
  'Apr',
  'May',
  'Jun',
  'Jul',
  'Aug',
  'Sep',
  'Oct',
  'Nov',
  'Dec',
] as const;

export type Instant = string | number | Date;

export function toMs(value: Instant): number {
  if (typeof value === 'number') return value;
  return (typeof value === 'string' ? new Date(value) : value).getTime();
}

interface Parts {
  year: number;
  month: number;
  day: number;
  hour: number;
  minute: number;
}

/** Wall-clock parts in Vienna, or null when the input is not a valid date. */
function viennaParts(value: Instant): Parts | null {
  const ms = toMs(value);
  if (!Number.isFinite(ms)) return null;
  const parts: Parts = { year: 0, month: 0, day: 0, hour: 0, minute: 0 };
  for (const { type, value: text } of partsFormat.formatToParts(ms)) {
    if (type in parts) parts[type as keyof Parts] = Number(text);
  }
  return parts;
}

const pad = (n: number): string => String(n).padStart(2, '0');

export const UNKNOWN_TIME = '--:--';

/** "10:15" */
export function formatTime(value: Instant): string {
  const p = viennaParts(value);
  return p ? `${pad(p.hour)}:${pad(p.minute)}` : UNKNOWN_TIME;
}

/** "2026-11-27" */
export function dateKey(value: Instant): string {
  const p = viennaParts(value);
  return p ? `${p.year}-${pad(p.month)}-${pad(p.day)}` : '';
}

/** Minutes since midnight on the Vienna wall clock. */
export function minutesOfDay(value: Instant): number {
  const p = viennaParts(value);
  return p ? p.hour * 60 + p.minute : 0;
}

/** Days since 1970-01-01 of a date key, or null if it is not a real calendar date. */
function keyToDays(key: string): number | null {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(key);
  if (!match) return null;
  const ms = Date.UTC(Number(match[1]), Number(match[2]) - 1, Number(match[3]));
  // Rejects 2026-02-31 and the like, which Date.UTC would roll over.
  return new Date(ms).toISOString().slice(0, 10) === key ? ms / DAY : null;
}

export function isDateKey(key: string | null | undefined): key is string {
  return typeof key === 'string' && keyToDays(key) !== null;
}

/** Calendar arithmetic, so DST changes never shift a day. */
export function addDays(key: string, days: number): string {
  const base = keyToDays(key);
  if (base === null) throw new RangeError(`Not a date: ${key}`);
  return new Date((base + days) * DAY).toISOString().slice(0, 10);
}

/** Whole days from one date key to another. */
export function daysBetween(from: string, to: string): number {
  const a = keyToDays(from);
  const b = keyToDays(to);
  if (a === null || b === null) throw new RangeError(`Not a date: ${from}, ${to}`);
  return b - a;
}

/** 0 = Monday … 6 = Sunday */
export function weekdayIndex(key: string): number {
  const days = keyToDays(key);
  if (days === null) throw new RangeError(`Not a date: ${key}`);
  return (((days + 3) % 7) + 7) % 7; // 1970-01-01 was a Thursday
}

export function mondayOf(key: string): string {
  return addDays(key, -weekdayIndex(key));
}

/** ISO 8601 week number (the "KW" on Austrian calendars). */
export function isoWeek(key: string): number {
  const thursday = addDays(mondayOf(key), 3);
  const firstThursday = addDays(mondayOf(`${thursday.slice(0, 4)}-01-04`), 3);
  return 1 + daysBetween(firstThursday, thursday) / 7;
}

function dayAndMonth(key: string): string {
  return `${Number(key.slice(8, 10))} ${MONTHS[Number(key.slice(5, 7)) - 1] ?? ''}`;
}

/** "Fri" or "Friday" */
export function weekdayName(key: string, style: 'short' | 'long' = 'short'): string {
  const names = style === 'short' ? WEEKDAYS : WEEKDAYS_LONG;
  return names[weekdayIndex(key)] ?? '';
}

/** "Fri 27 Nov", with the year when it differs from `todayKey`'s. */
export function formatDay(key: string, todayKey?: string, style: 'short' | 'long' = 'short') {
  if (!isDateKey(key)) return 'Unknown date';
  const year = todayKey && todayKey.slice(0, 4) !== key.slice(0, 4) ? ` ${key.slice(0, 4)}` : '';
  return `${weekdayName(key, style)} ${dayAndMonth(key)}${year}`;
}

/** "Today", "Tomorrow", "Yesterday" or "Fri 27 Nov" */
export function formatRelativeDay(key: string, todayKey: string): string {
  if (!isDateKey(key)) return 'Unknown date';
  const diff = daysBetween(todayKey, key);
  if (diff === 0) return 'Today';
  if (diff === 1) return 'Tomorrow';
  if (diff === -1) return 'Yesterday';
  return formatDay(key, todayKey);
}

/** "Fri 27 Nov, 10:15" */
export function formatDateTime(value: Instant, todayKey?: string): string {
  const key = dateKey(value);
  return key ? `${formatDay(key, todayKey)}, ${formatTime(value)}` : 'Unknown time';
}

/** "10:15–11:45", "10:15" without a duration, or with the end's date from 24 hours on. */
export function formatTimeRange(start: Instant, end: Instant): string {
  const startKey = dateKey(start);
  const endKey = dateKey(end);
  if (toMs(start) === toMs(end)) return formatTime(start);
  // Up to 24 hours the times alone are clear, even across midnight.
  if (!endKey || endKey === startKey || toMs(end) - toMs(start) < DAY) {
    return `${formatTime(start)}–${formatTime(end)}`;
  }
  return `${formatTime(start)} – ${formatDateTime(end)}`;
}

/** "Fri 27 Nov, 10:15–11:45" */
export function formatRange(start: Instant, end: Instant, todayKey?: string): string {
  const key = dateKey(start);
  return `${key ? formatDay(key, todayKey) : 'Unknown date'}, ${formatTimeRange(start, end)}`;
}

/** "30 Nov – 6 Dec 2026" */
export function formatWeekSpan(monday: string): string {
  const sunday = addDays(monday, 6);
  const sameYear = monday.slice(0, 4) === sunday.slice(0, 4);
  const sameMonth = sameYear && monday.slice(5, 7) === sunday.slice(5, 7);
  const start = sameMonth
    ? String(Number(monday.slice(8, 10)))
    : `${dayAndMonth(monday)}${sameYear ? '' : ` ${monday.slice(0, 4)}`}`;
  return `${start} – ${dayAndMonth(sunday)} ${sunday.slice(0, 4)}`;
}

/** Rough distance in words: "in 3 h", "2 d ago", "just now". */
export function formatDistance(target: Instant, now: Instant): string {
  const diff = toMs(target) - toMs(now);
  if (!Number.isFinite(diff)) return '';
  const abs = Math.abs(diff);
  if (abs < MINUTE) return diff > 0 ? 'in under 1 min' : 'just now';
  let text: string;
  if (abs < HOUR) {
    text = `${Math.floor(abs / MINUTE)} min`;
  } else if (abs < DAY) {
    const minutes = Math.floor(abs / MINUTE) % 60;
    text = `${Math.floor(abs / HOUR)} h${abs < 6 * HOUR && minutes ? ` ${minutes} min` : ''}`;
  } else {
    const hours = Math.floor(abs / HOUR) % 24;
    text = `${Math.floor(abs / DAY)} d${abs < 3 * DAY && hours ? ` ${hours} h` : ''}`;
  }
  return diff > 0 ? `in ${text}` : `${text} ago`;
}

/** Like formatDistance for something that already happened: the page's clock may lag behind. */
export function formatAgo(past: Instant, now: Instant): string {
  return formatDistance(Math.min(toMs(past), toMs(now)), now);
}

/** Backend messages are lower-case fragments; shown as a sentence. */
export function sentence(text: string): string {
  const trimmed = text.trim();
  if (!trimmed) return '';
  const first = trimmed.charAt(0).toLocaleUpperCase('de-AT') + trimmed.slice(1);
  return /[.!?…]$/.test(first) ? first : `${first}.`;
}

// Some values may be a plain date instead of a moment. A date lasts until its end in Vienna.

/** "Fri 27 Nov, 10:15", or "Fri 27 Nov" for a plain date. */
export function formatMoment(value: string, todayKey?: string): string {
  return isDateKey(value) ? formatDay(value, todayKey) : formatDateTime(value, todayKey);
}

export function hasBegun(value: string, now: Instant): boolean {
  return isDateKey(value) ? dateKey(now) >= value : toMs(now) >= toMs(value);
}

export function hasPassed(value: string, now: Instant): boolean {
  return isDateKey(value) ? dateKey(now) > value : toMs(now) > toMs(value);
}
