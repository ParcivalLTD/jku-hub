import { describe, expect, it } from 'vitest';
import type { NewsChange, NewsResponse } from './api/types';
import { KEEP_NEWS_MS, type NewsView } from './news';
import {
  appendPage,
  countSince,
  groupByDay,
  refreshFeed,
  startFeed,
  visitLine,
  type Feed,
} from './newsFeed';

const SINCE = '2030-11-26T10:00:00+01:00';

function change(id: number, detected_at = '2030-11-27T10:00:00+01:00'): NewsChange {
  return {
    id,
    kind: 'added',
    item_type: 'grade',
    item_id: id,
    title: `Change ${id}`,
    detected_at,
    old: null,
    new: null,
    course_key: null,
    url: null,
  };
}

const page = (ids: number[], next_before: number | null): NewsResponse => ({
  changes: ids.map((id) => change(id)),
  next_before,
  last_visit_at: null,
});

const ids = (feed: Feed): number[] => feed.changes.map((c) => c.id);

describe('visitLine', () => {
  const view = (shownAt: number): NewsView => ({
    news: { changes: [], deadlines: [] },
    since: SINCE,
    shownAt,
  });

  it('is the last visit of the API', () => {
    expect(visitLine(null, '2030-11-27T09:00:00+01:00', 0)).toBe('2030-11-27T09:00:00+01:00');
    expect(visitLine(null, null, 0)).toBeNull();
  });

  it('is the line Today still shows, although Today has recorded a visit since', () => {
    expect(visitLine(view(1000), '2030-11-27T09:00:00+01:00', 1000 + KEEP_NEWS_MS)).toBe(SINCE);
  });

  it('forgets that line when Today does', () => {
    const later = 1001 + KEEP_NEWS_MS;
    expect(visitLine(view(1000), '2030-11-27T09:00:00+01:00', later)).toBe(
      '2030-11-27T09:00:00+01:00',
    );
  });
});

describe('paging', () => {
  it('starts with the first page', () => {
    const feed = startFeed(page([9, 8], 8), SINCE);
    expect(ids(feed)).toEqual([9, 8]);
    expect(feed.nextBefore).toBe(8);
    expect(feed.since).toBe(SINCE);
  });

  it('appends older pages and keeps the line', () => {
    const feed = appendPage(startFeed(page([9, 8], 8), SINCE), page([7, 6], null));
    expect(ids(feed)).toEqual([9, 8, 7, 6]);
    expect(feed.nextBefore).toBeNull();
    expect(feed.since).toBe(SINCE);
  });

  it('shows nothing twice', () => {
    const feed = appendPage(startFeed(page([9, 8], 8), null), page([8, 7], 7));
    expect(ids(feed)).toEqual([9, 8, 7]);
  });
});

describe('refreshFeed', () => {
  const loaded = appendPage(startFeed(page([9, 8, 7], 7), SINCE), page([6, 5, 4], 4));

  it('puts new items on top and keeps the older pages', () => {
    const feed = refreshFeed(loaded, page([11, 10, 9], 9));
    expect(ids(feed)).toEqual([11, 10, 9, 8, 7, 6, 5, 4]);
    expect(feed.nextBefore).toBe(4);
    expect(feed.since).toBe(SINCE);
  });

  it('starts over when there is a gap, so nothing is skipped unseen', () => {
    const feed = refreshFeed(loaded, page([20, 19, 18], 18));
    expect(ids(feed)).toEqual([20, 19, 18]);
    expect(feed.nextBefore).toBe(18);
  });

  it('drops items that the new page no longer has', () => {
    expect(ids(refreshFeed(loaded, page([9, 7, 6], 6)))).toEqual([9, 7, 6, 5, 4]);
  });

  it('takes a complete answer as it is', () => {
    expect(ids(refreshFeed(loaded, page([9], null)))).toEqual([9]);
    expect(ids(refreshFeed(loaded, page([], null)))).toEqual([]);
    expect(refreshFeed(loaded, page([9], null)).nextBefore).toBeNull();
  });

  it('keeps the way to older pages when only the first one was loaded', () => {
    const first = startFeed(page([9, 8, 7], 7), SINCE);
    expect(refreshFeed(first, page([9, 8, 7], 7)).nextBefore).toBe(7);
    expect(refreshFeed(first, page([10, 9, 8], 8)).nextBefore).toBe(7);
  });
});

describe('groupByDay', () => {
  it('groups by the day in Vienna, not in UTC', () => {
    const days = groupByDay([
      change(3, '2030-11-27T23:30:00Z'),
      change(2, '2030-11-27T22:30:00Z'),
      change(1, '2030-11-26T23:30:00Z'),
    ]);
    expect(days.map((d) => [d.day, d.changes.map((c) => c.id)])).toEqual([
      ['2030-11-28', [3]],
      ['2030-11-27', [2, 1]],
    ]);
  });

  it('lists a day once even if the order is not strict', () => {
    const days = groupByDay([
      change(3, '2030-11-27T10:00:00+01:00'),
      change(2, '2030-11-26T10:00:00+01:00'),
      change(1, '2030-11-27T09:00:00+01:00'),
    ]);
    expect(days.map((d) => d.day)).toEqual(['2030-11-27', '2030-11-26']);
  });
});

describe('countSince', () => {
  const changes = [
    change(3, '2030-11-27T10:00:00+01:00'),
    change(2, '2030-11-26T10:00:01+01:00'),
    change(1, '2030-11-26T10:00:00+01:00'),
  ];

  it('counts what came after the last visit', () => {
    expect(countSince(changes, SINCE)).toBe(2);
    expect(countSince(changes, '2030-11-28T00:00:00+01:00')).toBe(0);
    expect(countSince(changes, '2030-11-01T00:00:00+01:00')).toBe(3);
  });

  it('counts nothing on the first visit', () => {
    expect(countSince(changes, null)).toBe(0);
  });

  it('compares moments, not texts', () => {
    expect(countSince(changes, '2030-11-26T09:00:00Z')).toBe(2);
  });
});
