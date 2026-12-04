import { api, ApiError, errorMessage, isSilent } from '../api/client';
import type { WeeklyPlan } from '../api/types';

/**
 * The weekly plan of the local model. Outlives the Today page, so that a plan that takes a while
 * is still there after a look at another page. Kept in memory only: never stored, never cached.
 */
export class WeeklyPlanner {
  plan = $state.raw<WeeklyPlan | null>(null);
  error = $state<string | null>(null);
  /** The HTTP status that came with `error`: 409 AI is off, 503 the model is unreachable. */
  errorStatus = $state<number | null>(null);
  busy = $state(false);

  #controller: AbortController | null = null;
  readonly #fetch: typeof api.weeklyPlan;

  constructor(fetch: typeof api.weeklyPlan = (...args) => api.weeklyPlan(...args)) {
    this.#fetch = fetch;
  }

  async generate(weekStart: string): Promise<void> {
    this.#controller?.abort();
    const controller = new AbortController();
    this.#controller = controller;
    this.busy = true;
    this.error = null;
    this.errorStatus = null;
    try {
      const plan = await this.#fetch(weekStart, controller.signal);
      if (controller.signal.aborted) return;
      this.plan = plan;
    } catch (error) {
      if (controller.signal.aborted || isSilent(error)) return;
      this.error = errorMessage(error);
      this.errorStatus = error instanceof ApiError ? error.status : null;
    } finally {
      if (this.#controller === controller) {
        this.#controller = null;
        this.busy = false;
      }
    }
  }

  /** Stops waiting for the model; the plan shown so far stays. */
  cancel(): void {
    this.#controller?.abort();
    this.#controller = null;
    this.busy = false;
  }
}

export const weeklyPlanner = new WeeklyPlanner();
