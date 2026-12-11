import { api, savedAt } from '../api/client';
import type { TodayResponse } from '../api/types';
import { mergeNews, type NewsView } from '../news';
import { clock } from './clock.svelte';
import { Resource } from './resource.svelte';

/** Outlives the Today page, so the list is still there after a look at another page. */
class TodayNews {
  view = $state.raw<NewsView | null>(null);

  update(answer: TodayResponse): void {
    this.view = mergeNews(this.view, answer, Date.now());
  }
}

export const todayNews = new TodayNews();

export interface TodayDeps {
  today: (signal: AbortSignal) => Promise<TodayResponse>;
  /** Called with every answer. */
  loaded?: (answer: TodayResponse) => void;
}

/**
 * GET /api/today, shared by the Today page and the home page's glance cards. Loads that overlap
 * share one request. Only the Today page records the visit (POST /api/visit).
 */
export class TodayStore {
  readonly resource = new Resource<TodayResponse>();
  readonly #deps: TodayDeps;
  #inflight: Promise<TodayResponse | null> | null = null;

  constructor(deps: TodayDeps) {
    this.#deps = deps;
  }

  load(): Promise<TodayResponse | null> {
    this.#inflight ??= this.#load().finally(() => (this.#inflight = null));
    return this.#inflight;
  }

  async #load(): Promise<TodayResponse | null> {
    const answer = await this.resource.load((signal) => this.#deps.today(signal));
    if (answer) this.#deps.loaded?.(answer);
    return answer;
  }
}

export const today = new TodayStore({
  today: (signal) => api.today(signal),
  loaded: (answer) => {
    // The offline copy's "now" is long past.
    if (savedAt(answer) === null) clock.sync(answer.now);
    todayNews.update(answer);
  },
});
