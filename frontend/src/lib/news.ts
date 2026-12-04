import type { News, TodayResponse } from './api/types';
import { MINUTE } from './time';

/**
 * "New since your last visit" as shown on Today. The visit is recorded a few seconds after the
 * page appears, after which the API has nothing new to report. Keeping the list for a while means
 * it does not vanish from under the reader on a refresh or after a look at another page.
 */
export interface NewsView {
  news: News;
  since: string | null;
  /** When the list was first shown. */
  shownAt: number;
}

export const KEEP_NEWS_MS = 30 * MINUTE;

type Answer = Pick<TodayResponse, 'new_since_last_visit' | 'last_visit_at'>;

export function mergeNews(previous: NewsView | null, answer: Answer, now: number): NewsView {
  const incoming = answer.new_since_last_visit;
  if (!previous || now - previous.shownAt > KEEP_NEWS_MS) {
    return { news: incoming, since: answer.last_visit_at, shownAt: now };
  }
  return {
    news: {
      changes: mergeById(previous.news.changes, incoming.changes),
      deadlines: mergeById(previous.news.deadlines, incoming.deadlines),
    },
    since: previous.since,
    shownAt: previous.shownAt,
  };
}

/** Newer versions win, unseen items come first. */
function mergeById<T extends { id: number }>(previous: readonly T[], incoming: readonly T[]): T[] {
  const ids = new Set(incoming.map((item) => item.id));
  return [...incoming, ...previous.filter((item) => !ids.has(item.id))];
}
