import type { HubEvent } from './api/types';
import { dateKey, HOUR, minutesOfDay, toMs } from './time';

export interface Span {
  /** Minutes since midnight, 0–1440. */
  start: number;
  end: number;
}

export interface Placed<T> {
  item: T;
  span: Span;
  /** 0-based column inside its group of overlapping events. */
  column: number;
  /** Number of columns that group is divided into. */
  columns: number;
}

const DAY_MINUTES = 24 * 60;
/** Shorter events are drawn this tall, so they must also be laid out this tall. */
export const MIN_SPAN = 30;

/**
 * Side-by-side layout: events that overlap, directly or through a chain of others, share the
 * width evenly. Events that only touch (one ends when the next starts) do not overlap.
 */
export function layoutDay<T>(items: readonly { item: T; span: Span }[]): Placed<T>[] {
  const sorted = items
    .map(({ item, span }) => ({ item, span: clampSpan(span) }))
    .sort((a, b) => a.span.start - b.span.start || b.span.end - a.span.end);

  const placed: Placed<T>[] = [];
  let group: Placed<T>[] = [];
  let columnEnds: number[] = [];
  let groupEnd = -1;

  const closeGroup = (): void => {
    for (const entry of group) entry.columns = columnEnds.length;
    placed.push(...group);
    group = [];
    columnEnds = [];
  };

  for (const { item, span } of sorted) {
    if (span.start >= groupEnd) {
      closeGroup();
      groupEnd = -1;
    }
    let column = columnEnds.findIndex((end) => end <= span.start);
    if (column === -1) column = columnEnds.length;
    columnEnds[column] = span.end;
    groupEnd = Math.max(groupEnd, span.end);
    group.push({ item, span, column, columns: 1 });
  }
  closeGroup();
  return placed;
}

function clampSpan(span: Span): Span {
  const start = Math.min(Math.max(span.start, 0), DAY_MINUTES - MIN_SPAN);
  const end = Math.min(Math.max(span.end, start + MIN_SPAN), DAY_MINUTES);
  return { start, end };
}

/** The part of an event that falls on `day`, or null if none of it does. */
export function spanOnDay(event: Pick<HubEvent, 'start' | 'end'>, day: string): Span | null {
  const startKey = dateKey(event.start);
  const endKey = dateKey(event.end);
  if (!startKey || !endKey || startKey > day || endKey < day) return null;
  const start = startKey < day ? 0 : minutesOfDay(event.start);
  const end = endKey > day ? DAY_MINUTES : minutesOfDay(event.end);
  // Ends exactly at midnight: belongs to the day before.
  if (endKey === day && end === 0 && startKey < day) return null;
  return { start, end };
}

/** Covers at least one whole Vienna day (23 h on the day the clocks go forward). */
export function isAllDay(event: Pick<HubEvent, 'start' | 'end'>): boolean {
  return (
    minutesOfDay(event.start) === 0 &&
    minutesOfDay(event.end) === 0 &&
    toMs(event.end) - toMs(event.start) >= 23 * HOUR
  );
}

export interface DayLayout {
  date: string;
  allDay: HubEvent[];
  timed: Placed<HubEvent>[];
}

/** Lays out one day. Events the API put on this day are never dropped. */
export function layoutEvents(date: string, events: readonly HubEvent[]): DayLayout {
  const allDay = events.filter(isAllDay);
  const timed = events
    .filter((event) => !isAllDay(event))
    .map((item) => ({
      item,
      span: spanOnDay(item, date) ?? {
        start: minutesOfDay(item.start),
        end: minutesOfDay(item.end),
      },
    }));
  return { date, allDay, timed: layoutDay(timed) };
}

/** Whole hours the grid has to show. */
export function hourRange(
  days: readonly DayLayout[],
  fallback: { from: number; to: number } = { from: 8, to: 19 },
): { from: number; to: number } {
  let { from, to } = fallback;
  for (const day of days) {
    for (const { span } of day.timed) {
      from = Math.min(from, Math.floor(span.start / 60));
      to = Math.max(to, Math.ceil(span.end / 60));
    }
  }
  return { from, to };
}
