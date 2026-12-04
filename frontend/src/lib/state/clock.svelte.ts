import { dateKey, MINUTE, toMs } from '../time';

/** The current time, corrected by the difference to the server's clock. */
class Clock {
  #local = $state(Date.now());
  #offset = $state(0);

  /** Milliseconds; changes every second. */
  readonly now = $derived(this.#local + this.#offset);
  /** The same, but changes only every minute: for anything that does not show seconds. */
  readonly minute = $derived(Math.floor(this.now / MINUTE) * MINUTE);
  /** Today's date in Vienna. */
  readonly today = $derived(dateKey(this.minute));

  start(): () => void {
    const tick = (): void => {
      this.#local = Date.now();
    };
    tick();
    const timer = setInterval(tick, 1000);
    // Timers are throttled in background tabs, so catch up as soon as the tab is back.
    document.addEventListener('visibilitychange', tick);
    return () => {
      clearInterval(timer);
      document.removeEventListener('visibilitychange', tick);
    };
  }

  /** Adopts the server's time as reported by GET /api/today. */
  sync(serverNow: string): void {
    const offset = toMs(serverNow) - Date.now();
    if (Number.isFinite(offset)) this.#offset = offset;
  }

  /** The same from an HTTP Date header, which only has whole seconds. */
  syncRoughly(dateHeader: string): void {
    const offset = toMs(dateHeader) + 500 - Date.now();
    if (Math.abs(offset - this.#offset) > 2000) this.#offset = offset;
  }
}

export const clock = new Clock();
