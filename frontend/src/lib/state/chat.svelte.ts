// The chat with Claude: the open thread and the answer being written, kept here rather than in a
// page so that the answer keeps streaming while the page changes, e.g. to /chat/<id> once the
// thread is saved.

import { api, ApiError, errorMessage } from '../api/client';
import type { AskBody, ChatEvent, ChatThread, ChatThreadInfo } from '../api/types';
import { EMPTY_CHAT, reduce, type ChatAction, type ChatView } from '../chat/reducer';
import { Resource } from './resource.svelte';
import { markStopped } from './stopped.svelte';

export interface ChatDeps {
  askChat: (body: AskBody, signal: AbortSignal) => Promise<AsyncIterable<ChatEvent>>;
  chatThread: (id: number) => Promise<ChatThread>;
  /** Called when the list of threads may have changed: a thread was saved or answered. */
  threadsChanged?: () => void;
}

export interface LoadError {
  /** HTTP status, or 0 when no usable answer arrived. */
  status: number;
  message: string;
}

const now = (): string => new Date().toISOString();

const isAbort = (error: unknown): boolean =>
  error instanceof DOMException && error.name === 'AbortError';

export class ChatStore {
  view = $state.raw<ChatView>(EMPTY_CHAT);
  /** The status of the last request that failed before its answer began, e.g. 409. */
  errorStatus = $state<number | null>(null);
  /** Why the last thread could not be opened. */
  loadError = $state.raw<LoadError | null>(null);

  readonly streaming = $derived(this.view.pending?.streaming ?? false);
  readonly threadId = $derived(this.view.threadId);

  readonly #deps: ChatDeps;
  #controller: AbortController | null = null;
  /** Counts loads and questions: a load that finishes after a newer one began is stale. */
  #seq = 0;
  #threadHandlers: ((id: number) => void)[] = [];

  constructor(
    deps: ChatDeps = {
      askChat: (body, signal) => api.askChat(body, signal),
      chatThread: (id) => api.chatThread(id),
    },
  ) {
    this.#deps = deps;
  }

  /** Called with the thread's id as soon as the question is saved. Returns the unsubscriber. */
  onThread(handler: (id: number) => void): () => void {
    this.#threadHandlers = [...this.#threadHandlers, handler];
    return () => {
      this.#threadHandlers = this.#threadHandlers.filter((h) => h !== handler);
    };
  }

  /** Asks in the open thread, or in a new one. False while an answer is being written. */
  ask(question: string): boolean {
    if (this.streaming) return false;
    this.#seq += 1;
    this.errorStatus = null;
    this.loadError = null;
    const body: AskBody = { thread_id: this.threadId, question };
    const controller = new AbortController();
    this.#controller = controller;
    this.#dispatch({ type: 'start', question, at: now() });
    void this.#stream(body, controller);
    return true;
  }

  /**
   * Stops the answer: the question stays, the partial answer is dropped, and the question is
   * remembered as stopped rather than unanswered.
   */
  stop(): void {
    if (this.view.pending?.streaming) {
      const asked = this.view.turns.filter((turn) => turn.role === 'user').length;
      markStopped(this.threadId, asked);
    }
    this.#controller?.abort();
    this.#controller = null;
    this.#dispatch({ type: 'stopped', at: now() });
  }

  /** Asks the failed question again. */
  retry(): boolean {
    const pending = this.view.pending;
    if (pending?.error == null) return false;
    return this.ask(pending.question);
  }

  /** Opens a thread. The answer being written in another thread is stopped, like with Stop. */
  async load(id: number): Promise<void> {
    if (id === this.threadId && this.streaming) return;
    if (this.streaming) this.stop();
    const seq = ++this.#seq;
    this.loadError = null;
    try {
      const thread = await this.#deps.chatThread(id);
      if (seq !== this.#seq) return;
      this.errorStatus = null;
      this.#dispatch({ type: 'loaded', thread });
    } catch (error) {
      if (seq !== this.#seq) return;
      const status = error instanceof ApiError ? error.status : 0;
      this.loadError = { status, message: errorMessage(error) };
    }
  }

  /** A new chat. */
  clear(): void {
    if (this.streaming) this.stop();
    this.#seq += 1;
    this.errorStatus = null;
    this.loadError = null;
    this.view = EMPTY_CHAT;
  }

  #dispatch(action: ChatAction): void {
    this.view = reduce(this.view, action);
  }

  async #stream(body: AskBody, controller: AbortController): Promise<void> {
    let events: AsyncIterable<ChatEvent>;
    try {
      events = await this.#deps.askChat(body, controller.signal);
    } catch (error) {
      if (controller.signal.aborted || isAbort(error)) return;
      this.errorStatus = error instanceof ApiError ? error.status : 0;
      this.#dispatch({
        type: 'event',
        event: { type: 'error', message: errorMessage(error) },
        at: now(),
      });
      this.#dispatch({ type: 'event', event: { type: 'done' }, at: now() });
      return;
    }
    for await (const event of events) {
      // Stopped: what is still on its way belongs to no answer on screen.
      if (controller.signal.aborted) return;
      const isNew = this.threadId === null;
      this.#dispatch({ type: 'event', event, at: now() });
      if (event.type === 'thread') {
        if (isNew) this.#deps.threadsChanged?.();
        for (const handler of this.#threadHandlers) handler(event.id);
      } else if (event.type === 'done') {
        this.#deps.threadsChanged?.();
      }
    }
    if (this.#controller === controller) this.#controller = null;
  }
}

export interface ChatThreadsDeps {
  chatThreads: (signal: AbortSignal) => Promise<ChatThreadInfo[]>;
  deleteChatThread: (id: number) => Promise<void>;
  /** The open chat, cleared when its thread is deleted. */
  chat: Pick<ChatStore, 'threadId' | 'clear'>;
}

/** The saved threads, newest first as JKU Hub sends them. */
export class ChatThreadsStore {
  readonly #resource = new Resource<ChatThreadInfo[]>();
  readonly #deps: ChatThreadsDeps;

  readonly list = $derived(this.#resource.data ?? []);
  readonly error = $derived(this.#resource.error);

  constructor(deps: ChatThreadsDeps) {
    this.#deps = deps;
  }

  async refresh(): Promise<void> {
    await this.#resource.load((signal) => this.#deps.chatThreads(signal));
  }

  /** Deletes a thread; rejects with the ApiError when it was not deleted. */
  async deleteThread(id: number): Promise<void> {
    await this.#deps.deleteChatThread(id);
    if (this.#deps.chat.threadId === id) this.#deps.chat.clear();
    await this.refresh();
  }
}

export const chat = new ChatStore({
  askChat: (body, signal) => api.askChat(body, signal),
  chatThread: (id) => api.chatThread(id),
  threadsChanged: () => void chatThreads.refresh(),
});

export const chatThreads = new ChatThreadsStore({
  chatThreads: (signal) => api.chatThreads(signal),
  deleteChatThread: (id) => api.deleteChatThread(id),
  chat,
});
