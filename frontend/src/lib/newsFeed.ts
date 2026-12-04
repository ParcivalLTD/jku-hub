import type { NewsChange, NewsResponse } from './api/types';
import { KEEP_NEWS_MS, type NewsView } from './news';
import { dateKey, toMs } from './time';

/** The news pages loaded so far, newest first. */
export interface Feed {
  changes: NewsChange[];
  /** Where the next older page starts; null when everything is loaded. */
  nextBefore: number | null;
  /** The last visit before this one. Stays the same while the feed is on screen. */
  since: string | null;
}

/**
 * Looking at Today records a visit a few seconds later, after which the API's last visit is "now".
 * While Today still shows its list, the feed therefore draws the line at the same moment.
 */
export function visitLine(
  today: NewsView | null,
  lastVisitAt: string | null,
  now: number,
): string | null {
  return today && now - today.shownAt <= KEEP_NEWS_MS ? today.since : lastVisitAt;
}

export function startFeed(page: NewsResponse, since: string | null): Feed {
  return { changes: page.changes, nextBefore: page.next_before, since };
}

export function appendPage(feed: Feed, page: NewsResponse): Feed {
  const known = new Set(feed.changes.map((change) => change.id));
  return {
    ...feed,
    changes: [...feed.changes, ...page.changes.filter((change) => !known.has(change.id))],
    nextBefore: page.next_before,
  };
}

/** A fresh first page on top of what is loaded. Older pages stay unless there is a gap between. */
export function refreshFeed(feed: Feed, page: NewsResponse): Feed {
  const ids = new Set(page.changes.map((change) => change.id));
  const touches = feed.changes.some((change) => ids.has(change.id));
  const oldest = Math.min(...ids);
  const older = touches ? feed.changes.filter((change) => change.id < oldest) : [];
  if (page.next_before === null || older.length === 0) {
    return { ...feed, changes: page.changes, nextBefore: page.next_before };
  }
  return { ...feed, changes: [...page.changes, ...older] };
}

export interface NewsDay {
  day: string;
  changes: NewsChange[];
}

export function groupByDay(changes: readonly NewsChange[]): NewsDay[] {
  const days = new Map<string, NewsChange[]>();
  for (const change of changes) {
    const day = dateKey(change.detected_at);
    const list = days.get(day);
    if (list) list.push(change);
    else days.set(day, [change]);
  }
  return [...days].map(([day, list]) => ({ day, changes: list }));
}

/** How many of the changes, counted from the newest, came after the last visit. */
export function countSince(changes: readonly NewsChange[], since: string | null): number {
  if (since === null) return 0;
  const limit = toMs(since);
  const seen = changes.findIndex((change) => toMs(change.detected_at) <= limit);
  return seen === -1 ? changes.length : seen;
}
