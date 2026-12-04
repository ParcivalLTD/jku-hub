import { api, ApiError, errorMessage, isSilent } from '../api/client';
import type { StartBody, Timer } from '../api/types';
import { MINUTE, sentence } from '../time';
import { Resource } from './resource.svelte';

const POLL_MS = MINUTE;

/** The study timer: shared by the header and the timer page. The running clock is the server's. */
class StudyTimer {
  readonly resource = new Resource<Timer>();
  readonly running = $derived(this.resource.data?.running ?? null);

  /** The action being sent. */
  busy = $state<'start' | 'stop' | null>(null);
  actionError = $state<string | null>(null);

  #timer: ReturnType<typeof setTimeout> | null = null;
  #active = false;

  start(): () => void {
    this.#active = true;
    const onVisible = (): void => {
      if (document.visibilityState === 'visible') void this.refresh();
    };
    document.addEventListener('visibilitychange', onVisible);
    void this.refresh();
    return () => {
      this.#active = false;
      document.removeEventListener('visibilitychange', onVisible);
      this.#clearTimer();
      this.resource.cancel();
    };
  }

  async refresh(): Promise<void> {
    this.#clearTimer();
    await this.resource.load((signal) => api.timer(signal));
    if (this.#active && document.visibilityState !== 'hidden') {
      this.#timer = setTimeout(() => void this.refresh(), POLL_MS);
    }
  }

  async begin(body: StartBody): Promise<void> {
    await this.#act('start', () => api.startTimer(body), 'The timer did not start.');
  }

  async stop(): Promise<void> {
    await this.#act('stop', () => api.stopTimer(), 'The timer did not stop.');
  }

  async #act(kind: 'start' | 'stop', send: () => Promise<unknown>, failed: string) {
    if (this.busy) return;
    this.busy = kind;
    this.actionError = null;
    try {
      await send();
    } catch (error) {
      if (!isSilent(error)) this.actionError = `${failed} ${sentence(errorMessage(error))}`;
      // 409: started or stopped elsewhere; the refresh below shows how it is now.
      if (!(error instanceof ApiError) || error.status === 0) return;
    } finally {
      this.busy = null;
    }
    await this.refresh();
  }

  #clearTimer(): void {
    if (this.#timer) clearTimeout(this.#timer);
    this.#timer = null;
  }
}

export const studyTimer = new StudyTimer();
