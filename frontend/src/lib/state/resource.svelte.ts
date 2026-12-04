import { ApiError, errorMessage, isSilent, savedAt } from '../api/client';
import { toMs } from '../time';

/**
 * Data loaded from the API together with its loading and error state. A failed refresh keeps the
 * data that is already there and reports the error next to it.
 */
export class Resource<T> {
  data = $state.raw<T | null>(null);
  error = $state<string | null>(null);
  /** The HTTP status that came with `error`; 0 or null when there was none. */
  errorStatus = $state<number | null>(null);
  pending = $state(false);
  /** When `data` was fetched, by this device's clock: for the offline copy, when it was kept. */
  loadedAt = $state<number | null>(null);

  #controller: AbortController | null = null;

  async load(fetcher: (signal: AbortSignal) => Promise<T>): Promise<T | null> {
    this.#controller?.abort();
    const controller = new AbortController();
    this.#controller = controller;
    this.pending = true;
    try {
      const data = await fetcher(controller.signal);
      if (controller.signal.aborted) return null;
      this.data = data;
      this.error = null;
      this.errorStatus = null;
      const saved = savedAt(data);
      this.loadedAt = saved === null ? Date.now() : toMs(saved);
      return data;
    } catch (error) {
      if (!controller.signal.aborted && !isSilent(error)) {
        this.error = errorMessage(error);
        this.errorStatus = error instanceof ApiError ? error.status : null;
      }
      return null;
    } finally {
      if (this.#controller === controller) this.pending = false;
    }
  }

  /** Forget everything, for example before loading another week. */
  reset(): void {
    this.cancel();
    this.data = null;
    this.error = null;
    this.errorStatus = null;
    this.loadedAt = null;
  }

  cancel(): void {
    this.#controller?.abort();
    this.#controller = null;
    this.pending = false;
  }
}
