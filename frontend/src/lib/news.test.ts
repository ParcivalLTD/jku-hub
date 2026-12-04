import { describe, expect, it } from 'vitest';
import type { Change, TodayResponse } from './api/types';
import { KEEP_NEWS_MS, mergeNews } from './news';

function change(id: number, title = `Change ${id}`): Change {
  return {
    id,
    kind: 'moved',
    item_type: 'event',
    item_id: id,
    title,
    detected_at: '2026-11-27T10:00:00+01:00',
    old: null,
    new: null,
  };
}

type Answer = Pick<TodayResponse, 'new_since_last_visit' | 'last_visit_at'>;

function answer(last_visit_at: string | null, ...changes: Change[]): Answer {
  return { last_visit_at, new_since_last_visit: { changes, deadlines: [] } };
}

const FIRST = '2026-11-25T10:00:00+01:00';
const SECOND = '2026-11-27T10:00:00+01:00';

describe('mergeNews', () => {
  it('takes the first answer as it is', () => {
    const view = mergeNews(null, answer(FIRST, change(1)), 0);
    expect(view.news.changes).toEqual([change(1)]);
    expect(view.since).toBe(FIRST);
  });

  it('keeps showing the list after the visit was recorded', () => {
    const before = mergeNews(null, answer(FIRST, change(1)), 0);
    const after = mergeNews(before, answer(SECOND), 10_000);
    expect(after.news.changes).toEqual([change(1)]);
    expect(after.since).toBe(FIRST);
  });

  it('puts newer items first and does not repeat any', () => {
    const before = mergeNews(null, answer(FIRST, change(1), change(2)), 0);
    const after = mergeNews(before, answer(SECOND, change(3), change(2, 'Newer title')), 10_000);
    expect(after.news.changes).toEqual([change(3), change(2, 'Newer title'), change(1)]);
  });

  it('starts over after a while, however often it was refreshed', () => {
    let view = mergeNews(null, answer(FIRST, change(1)), 0);
    view = mergeNews(view, answer(SECOND), KEEP_NEWS_MS);
    expect(view.news.changes).toEqual([change(1)]);
    view = mergeNews(view, answer(SECOND, change(4)), KEEP_NEWS_MS + 1);
    expect(view.news.changes).toEqual([change(4)]);
    expect(view.since).toBe(SECOND);
  });
});
