import { describe, expect, it } from 'vitest';
import type { HubEvent } from './api/types';
import { hourRange, isAllDay, layoutDay, layoutEvents, MIN_SPAN, spanOnDay } from './weekLayout';

function makeEvent(id: number, start: string, end: string): HubEvent {
  return {
    id,
    kind: 'course',
    title: `Seminar ${id}`,
    lva_nr: '999.001',
    course_type: null,
    lecturer: null,
    start,
    end,
    location: null,
    room: null,
    status: 'scheduled',
    change: null,
    source: 'test',
    course_key: null,
  };
}

describe('layoutDay', () => {
  it('lays out a single item in one full-width column', () => {
    const placed = layoutDay([{ item: 'A', span: { start: 540, end: 600 } }]);
    expect(placed).toEqual([{ item: 'A', span: { start: 540, end: 600 }, column: 0, columns: 1 }]);
  });

  it('splits two overlapping items into two columns', () => {
    const placed = layoutDay([
      { item: 'A', span: { start: 540, end: 600 } },
      { item: 'B', span: { start: 570, end: 630 } },
    ]);
    expect(placed).toEqual([
      { item: 'A', span: { start: 540, end: 600 }, column: 0, columns: 2 },
      { item: 'B', span: { start: 570, end: 630 }, column: 1, columns: 2 },
    ]);
  });

  it('keeps a chain in 2 columns when the first and last do not overlap', () => {
    // A overlaps B, B overlaps C, A does not overlap C.
    const placed = layoutDay([
      { item: 'A', span: { start: 540, end: 600 } },
      { item: 'B', span: { start: 590, end: 660 } },
      { item: 'C', span: { start: 650, end: 720 } },
    ]);
    expect(placed).toEqual([
      { item: 'A', span: { start: 540, end: 600 }, column: 0, columns: 2 },
      { item: 'B', span: { start: 590, end: 660 }, column: 1, columns: 2 },
      { item: 'C', span: { start: 650, end: 720 }, column: 0, columns: 2 },
    ]);
  });

  it('does not treat touching events as overlapping', () => {
    const placed = layoutDay([
      { item: 'A', span: { start: 540, end: 600 } },
      { item: 'B', span: { start: 600, end: 660 } },
    ]);
    expect(placed).toEqual([
      { item: 'A', span: { start: 540, end: 600 }, column: 0, columns: 1 },
      { item: 'B', span: { start: 600, end: 660 }, column: 0, columns: 1 },
    ]);
  });

  it('gives the same columns regardless of input order', () => {
    const placed = layoutDay([
      { item: 'B', span: { start: 570, end: 630 } },
      { item: 'A', span: { start: 540, end: 600 } },
    ]);
    expect(placed).toEqual([
      { item: 'A', span: { start: 540, end: 600 }, column: 0, columns: 2 },
      { item: 'B', span: { start: 570, end: 630 }, column: 1, columns: 2 },
    ]);
  });

  it('clamps spans to the day and to MIN_SPAN', () => {
    expect(layoutDay([{ item: 'A', span: { start: -10, end: 2000 } }])[0]?.span).toEqual({
      start: 0,
      end: 1440,
    });
    expect(layoutDay([{ item: 'A', span: { start: 1430, end: 1435 } }])[0]?.span).toEqual({
      start: 1410,
      end: 1440,
    });
    expect(layoutDay([{ item: 'A', span: { start: 600, end: 605 } }])[0]?.span).toEqual({
      start: 600,
      end: 630,
    });
  });

  it('gives three mutually overlapping items three columns', () => {
    const placed = layoutDay([
      { item: 'A', span: { start: 540, end: 660 } },
      { item: 'B', span: { start: 560, end: 660 } },
      { item: 'C', span: { start: 580, end: 660 } },
    ]);
    expect(placed.map((p) => [p.item, p.column, p.columns])).toEqual([
      ['A', 0, 3],
      ['B', 1, 3],
      ['C', 2, 3],
    ]);
  });

  it('reuses a column that has just become free', () => {
    const placed = layoutDay([
      { item: 'A', span: { start: 540, end: 600 } },
      { item: 'B', span: { start: 550, end: 700 } },
      { item: 'C', span: { start: 600, end: 660 } },
    ]);
    expect(placed.map((p) => [p.item, p.column, p.columns])).toEqual([
      ['A', 0, 2],
      ['B', 1, 2],
      ['C', 0, 2],
    ]);
  });

  it('keeps a group open until its longest item ends', () => {
    const placed = layoutDay([
      { item: 'long', span: { start: 540, end: 720 } },
      { item: 'short', span: { start: 560, end: 600 } },
      { item: 'late', span: { start: 650, end: 700 } },
    ]);
    expect(placed.map((p) => [p.item, p.column, p.columns])).toEqual([
      ['long', 0, 2],
      ['short', 1, 2],
      ['late', 1, 2],
    ]);
  });

  it('gives an item after a crowded group the full width again', () => {
    const placed = layoutDay([
      { item: 'A', span: { start: 540, end: 660 } },
      { item: 'B', span: { start: 560, end: 600 } },
      { item: 'C', span: { start: 660, end: 720 } },
    ]);
    expect(placed.map((p) => [p.item, p.column, p.columns])).toEqual([
      ['A', 0, 2],
      ['B', 1, 2],
      ['C', 0, 1],
    ]);
  });

  it('draws a zero-length item at the minimum height, beside what it would cover', () => {
    const placed = layoutDay([
      { item: 'zero', span: { start: 600, end: 600 } },
      { item: 'next', span: { start: 615, end: 700 } },
    ]);
    expect(placed).toEqual([
      { item: 'zero', span: { start: 600, end: 600 + MIN_SPAN }, column: 0, columns: 2 },
      { item: 'next', span: { start: 615, end: 700 }, column: 1, columns: 2 },
    ]);
  });

  it('returns an empty array for no items', () => {
    expect(layoutDay([])).toEqual([]);
  });
});

describe('spanOnDay', () => {
  it('returns the minutes of a same-day event', () => {
    const event = { start: '2026-11-27T09:15:00Z', end: '2026-11-27T10:45:00Z' };
    expect(spanOnDay(event, '2026-11-27')).toEqual({ start: 615, end: 705 });
  });

  it('returns null for a day the event is not on', () => {
    const event = { start: '2026-11-27T09:15:00Z', end: '2026-11-27T10:45:00Z' };
    expect(spanOnDay(event, '2026-11-28')).toBeNull();
  });

  it('splits an event that crosses midnight between its two days', () => {
    const event = { start: '2026-11-27T22:00:00Z', end: '2026-11-28T01:00:00Z' };
    expect(spanOnDay(event, '2026-11-27')).toEqual({ start: 1380, end: 1440 });
    expect(spanOnDay(event, '2026-11-28')).toEqual({ start: 0, end: 120 });
  });

  it('does not put an event ending exactly at Vienna midnight on the next day', () => {
    const event = { start: '2026-11-27T22:00:00Z', end: '2026-11-27T23:00:00Z' };
    expect(spanOnDay(event, '2026-11-28')).toBeNull();
    expect(spanOnDay(event, '2026-11-27')).toEqual({ start: 1380, end: 1440 });
  });

  it('returns null for invalid dates', () => {
    expect(spanOnDay({ start: 'nope', end: 'nope' }, '2026-11-27')).toBeNull();
  });
});

describe('isAllDay', () => {
  it('is true for a whole Vienna day', () => {
    expect(isAllDay({ start: '2026-11-26T23:00:00Z', end: '2026-11-27T23:00:00Z' })).toBe(true);
  });

  it('is true for the 23 hour day when the clocks go forward', () => {
    expect(isAllDay({ start: '2026-03-28T23:00:00Z', end: '2026-03-29T22:00:00Z' })).toBe(true);
  });

  it('is false for a timed event', () => {
    expect(isAllDay({ start: '2026-11-27T09:00:00Z', end: '2026-11-27T10:30:00Z' })).toBe(false);
  });

  it('is false for a midnight start that is shorter than 23 hours', () => {
    expect(isAllDay({ start: '2026-11-26T23:00:00Z', end: '2026-11-27T09:00:00Z' })).toBe(false);
  });
});

describe('layoutEvents', () => {
  it('puts a whole-day event in allDay and nothing in timed', () => {
    const allDay = makeEvent(1, '2026-11-26T23:00:00Z', '2026-11-27T23:00:00Z');
    const layout = layoutEvents('2026-11-27', [allDay]);
    expect(layout.date).toBe('2026-11-27');
    expect(layout.allDay).toEqual([allDay]);
    expect(layout.timed).toEqual([]);
  });

  it('places a timed event with its minutes and a single column', () => {
    const timed = makeEvent(2, '2026-11-27T08:00:00Z', '2026-11-27T09:30:00Z');
    const layout = layoutEvents('2026-11-27', [timed]);
    expect(layout.allDay).toEqual([]);
    expect(layout.timed).toEqual([
      { item: timed, span: { start: 540, end: 630 }, column: 0, columns: 1 },
    ]);
  });

  it('clips a multi-day event to the whole day it covers', () => {
    const multi = makeEvent(3, '2026-11-25T08:00:00Z', '2026-11-29T08:00:00Z');
    const layout = layoutEvents('2026-11-27', [multi]);
    expect(layout.timed[0]?.span).toEqual({ start: 0, end: 1440 });
  });

  it.each(['2026-11-27T15:00:00+01:00', '2026-11-27T00:00:00+01:00', '2026-11-27T23:59:00+01:00'])(
    'keeps a zero-length event at %s inside the day and readable',
    (at) => {
      const span = layoutEvents('2026-11-27', [makeEvent(7, at, at)]).timed[0]?.span;
      expect(span).toBeDefined();
      expect((span?.end ?? 0) - (span?.start ?? 0)).toBe(MIN_SPAN);
      expect(span?.end).toBeLessThanOrEqual(1440);
    },
  );

  it('places events by the wall clock on the days the clocks change', () => {
    const spring = makeEvent(8, '2026-03-29T10:00:00+02:00', '2026-03-29T11:30:00+02:00');
    const autumn = makeEvent(9, '2026-10-25T10:00:00+01:00', '2026-10-25T11:30:00+01:00');
    expect(layoutEvents('2026-03-29', [spring]).timed[0]?.span).toEqual({ start: 600, end: 690 });
    expect(layoutEvents('2026-10-25', [autumn]).timed[0]?.span).toEqual({ start: 600, end: 690 });
  });

  it('keeps an event the API put on another day, using its clock times', () => {
    const stray = makeEvent(4, '2026-11-27T08:00:00Z', '2026-11-27T09:30:00Z');
    const layout = layoutEvents('2026-11-28', [stray]);
    expect(layout.timed).toHaveLength(1);
    expect(layout.timed[0]?.span).toEqual({ start: 540, end: 630 });
  });
});

describe('hourRange', () => {
  it('falls back to 8 to 19 with no events', () => {
    expect(hourRange([])).toEqual({ from: 8, to: 19 });
  });

  it('widens the start to the earlier event', () => {
    const early = makeEvent(5, '2026-11-27T05:30:00Z', '2026-11-27T17:30:00Z');
    expect(hourRange([layoutEvents('2026-11-27', [early])])).toEqual({ from: 6, to: 19 });
  });

  it('widens the end to the next full hour after the last event', () => {
    const late = makeEvent(6, '2026-11-27T19:30:00Z', '2026-11-27T20:30:00Z');
    expect(hourRange([layoutEvents('2026-11-27', [late])])).toEqual({ from: 8, to: 22 });
  });

  it('uses a custom fallback when there are no timed events', () => {
    expect(hourRange([], { from: 9, to: 17 })).toEqual({ from: 9, to: 17 });
  });
});
