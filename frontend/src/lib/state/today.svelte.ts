import type { TodayResponse } from '../api/types';
import { mergeNews, type NewsView } from '../news';

/** Outlives the Today page, so the list is still there after a look at another page. */
class TodayNews {
  view = $state.raw<NewsView | null>(null);

  update(answer: TodayResponse): void {
    this.view = mergeNews(this.view, answer, Date.now());
  }
}

export const todayNews = new TodayNews();
