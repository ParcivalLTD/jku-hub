import { SvelteSet } from 'svelte/reactivity';

/**
 * The questions whose answer the user stopped in this session, keyed by thread and by the
 * question's place among the thread's questions. Neither changes when the thread is loaded again
 * from JKU Hub, unlike the time the question was asked.
 */
export const stoppedQuestions = new SvelteSet<string>();

const key = (threadId: number | null, index: number): string => `${threadId ?? 'new'}:${index}`;

/** Remembers that the answer to the `index`th question (from 0) of the thread was stopped. */
export function markStopped(threadId: number | null, index: number): void {
  stoppedQuestions.add(key(threadId, index));
}

/** Whether that question was stopped, not left unanswered. */
export function isStopped(threadId: number | null, index: number): boolean {
  return stoppedQuestions.has(key(threadId, index));
}
