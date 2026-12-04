import { SvelteMap, SvelteSet } from 'svelte/reactivity';
import { api, errorMessage, isSilent } from '../api/client';
import type { Deadline, DeadlinePatch } from '../api/types';
import { overlayPatches, type PendingPatch } from '../deadlines';

export interface PatchFailure {
  message: string;
  title: string;
  patch: DeadlinePatch;
}

/** Optimistic done/hidden toggles with rollback and a visible error. */
export class DeadlineActions {
  #pending = $state.raw<PendingPatch[]>([]);
  #nextKey = 1;
  // Never rendered, so it need not be reactive.
  // eslint-disable-next-line svelte/prefer-svelte-reactivity
  #queues = new Map<number, Promise<void>>();

  /** Toggled since the list was loaded: these stay where they are. */
  readonly inPlace = new SvelteSet<number>();
  readonly failures = new SvelteMap<number, PatchFailure>();

  readonly #onSaved: (deadline: Deadline) => void;

  constructor(onSaved: (deadline: Deadline) => void) {
    this.#onSaved = onSaved;
  }

  overlay(deadlines: readonly Deadline[]): Deadline[] {
    return overlayPatches(deadlines, this.#pending);
  }

  isSaving(id: number): boolean {
    return this.#pending.some((p) => p.id === id);
  }

  patch(deadline: Deadline, patch: DeadlinePatch): Promise<void> {
    const { id, title } = deadline;
    const entry: PendingPatch = { key: this.#nextKey++, id, patch };
    this.#pending = [...this.#pending, entry];
    this.inPlace.add(id);
    this.failures.delete(id);

    // Requests for the same deadline run one after the other, so the last click wins.
    const previous = this.#queues.get(id) ?? Promise.resolve();
    const run = previous.then(async () => {
      try {
        this.#onSaved(await api.patchDeadline(id, patch));
      } catch (error) {
        if (!isSilent(error)) {
          this.failures.set(id, { message: errorMessage(error), title, patch });
        }
      } finally {
        this.#pending = this.#pending.filter((p) => p.key !== entry.key);
      }
    });
    this.#queues.set(id, run);
    return run;
  }

  dismiss(id: number): void {
    this.failures.delete(id);
  }

  /** The list was reloaded or the filters changed: sort everything afresh. */
  settle(): void {
    for (const id of [...this.inPlace]) {
      if (!this.isSaving(id)) this.inPlace.delete(id);
    }
  }
}
