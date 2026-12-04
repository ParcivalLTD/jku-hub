import { SvelteMap } from 'svelte/reactivity';
import type { AnswerInfo } from '../api/client';
import { oldestOf } from '../offline';
import { toMs } from '../time';

/** Whether the data on screen is the offline copy, and how old it is. */
class Offline {
  /** The latest answers came from the offline copy: JKU Hub cannot be reached. */
  active = $state(false);

  // When the data of each request of this page was fetched (milliseconds).
  readonly #times = new SvelteMap<string, number>();
  /** The oldest data on screen. */
  readonly since = $derived(oldestOf(this.#times.values()));

  #onBack: () => void = () => {};

  /** Called once JKU Hub answers again, so that pages replace the offline copy. */
  onBack(handler: () => void): void {
    this.#onBack = handler;
  }

  note({ method, path, savedAt }: AnswerInfo): void {
    if (savedAt === null) {
      if (method === 'GET') this.#times.set(path, Date.now());
      if (this.active) {
        this.active = false;
        this.#onBack();
      }
      return;
    }
    const at = toMs(savedAt);
    if (method === 'GET' && Number.isFinite(at)) this.#times.set(path, at);
    this.active = true;
  }

  /** Another page: only its own answers count from now on. */
  forgetTimes(): void {
    this.#times.clear();
  }
}

export const offline = new Offline();
