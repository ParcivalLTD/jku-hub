import { api } from '../api/client';
import type { SearchHit } from '../api/types';
import { DEBOUNCE_MS, groupHits, moveActive, normalizeQuery } from '../search';
import { Resource } from './resource.svelte';

export const INPUT_ID = 'hub-search';

/** For the "/" shortcut. */
export function focusSearch(): void {
  const input = document.getElementById(INPUT_ID);
  if (!(input instanceof HTMLInputElement)) return;
  input.focus();
  input.select();
}

/** The search field: waits until typing pauses, drops stale answers, tracks the active option. */
export class Search {
  /** Exactly what is in the field. */
  text = $state('');
  open = $state(false);
  /** Position in the flat list of hits; -1 is the field itself. */
  active = $state(-1);
  /** Typing has not paused yet, or the answer is still on its way. */
  waiting = $state(false);

  readonly #resource = new Resource<SearchHit[]>();
  readonly query = $derived(normalizeQuery(this.text));
  readonly error = $derived(this.waiting ? null : this.#resource.error);
  /** While waiting these are the hits of the text before, so that the list does not flicker. */
  readonly groups = $derived(groupHits(this.#resource.error ? [] : (this.#resource.data ?? [])));
  readonly count = $derived(this.groups.reduce((sum, group) => sum + group.hits.length, 0));
  readonly expanded = $derived(this.open && this.query !== '');

  #timer: ReturnType<typeof setTimeout> | null = null;

  type(text: string): void {
    this.text = text;
    this.open = true;
    this.active = -1;
    this.#clearTimer();
    // A running request is for an older text.
    this.#resource.cancel();
    if (this.query === '') {
      this.#resource.reset();
      this.waiting = false;
      return;
    }
    this.waiting = true;
    this.#timer = setTimeout(() => void this.run(), DEBOUNCE_MS);
  }

  /** Searches at once: after the pause, on Enter, or to try again. */
  async run(): Promise<void> {
    this.#clearTimer();
    const { query } = this;
    if (query === '') return;
    this.waiting = true;
    const hits = await this.#resource.load((signal) => api.search(query, signal));
    // Other options now.
    if (hits) this.active = -1;
    // A newer text ends its own waiting.
    if (this.#timer === null && !this.#resource.pending) this.waiting = false;
  }

  move(direction: 1 | -1): void {
    this.open = true;
    this.active = moveActive(this.active, this.count, direction);
  }

  close(): void {
    this.open = false;
    this.active = -1;
  }

  clear(): void {
    this.type('');
    this.close();
  }

  #clearTimer(): void {
    if (this.#timer !== null) clearTimeout(this.#timer);
    this.#timer = null;
  }
}
