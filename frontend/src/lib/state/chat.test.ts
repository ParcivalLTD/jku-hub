import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '../api/client';
import type { AskBody, ChatEvent, ChatThread, ChatThreadInfo } from '../api/types';
import { EMPTY_CHAT } from '../chat/reducer';
import { ChatStore, ChatThreadsStore } from './chat.svelte';
import { isStopped, stoppedQuestions } from './stopped.svelte';

/** An answer stream that yields what the test pushes, and simply ends once aborted. */
class FakeStream implements AsyncIterable<ChatEvent> {
  readonly #queue: ChatEvent[] = [];
  #wake: () => void = () => {};

  constructor(private readonly signal: AbortSignal) {
    signal.addEventListener('abort', () => this.#wake());
  }

  push(...events: ChatEvent[]): void {
    this.#queue.push(...events);
    this.#wake();
  }

  async *[Symbol.asyncIterator](): AsyncGenerator<ChatEvent> {
    for (;;) {
      if (this.signal.aborted) return;
      const event = this.#queue.shift();
      if (event) {
        yield event;
        if (event.type === 'done') return;
      } else {
        await new Promise<void>((resolve) => (this.#wake = resolve));
      }
    }
  }
}

interface Ask {
  body: AskBody;
  signal: AbortSignal;
  stream: FakeStream;
  /** The answer begins. */
  begin: () => void;
  /** The request fails before the answer begins. */
  fail: (error: unknown) => void;
}

interface Load {
  id: number;
  resolve: (thread: ChatThread) => void;
  reject: (error: unknown) => void;
}

const asks: Ask[] = [];
const loads: Load[] = [];
let threadsChanged: ReturnType<typeof vi.fn<() => void>>;
let chat: ChatStore;

const flush = (): Promise<void> => new Promise((resolve) => setTimeout(resolve, 0));

const thread = (id: number, title = `Thread ${id}`): ChatThread => ({
  id,
  title,
  turns: [{ role: 'user', text: `Hi ${id}`, at: '2030-11-26T09:00:00+01:00' }],
});

function lastAsk(): Ask {
  const ask = asks.at(-1);
  if (!ask) throw new Error('nothing asked');
  return ask;
}

/** Asks, lets the answer begin, and sends the thread event. */
async function askAndSave(question = 'What is for lunch?', id = 7): Promise<Ask> {
  expect(chat.ask(question)).toBe(true);
  const ask = lastAsk();
  ask.begin();
  ask.stream.push({ type: 'thread', id, title: 'Lunch' });
  await flush();
  return ask;
}

beforeEach(() => {
  stoppedQuestions.clear();
  asks.length = 0;
  loads.length = 0;
  threadsChanged = vi.fn<() => void>();
  chat = new ChatStore({
    askChat: (body, signal) =>
      new Promise((resolve, reject) => {
        const stream = new FakeStream(signal);
        signal.addEventListener('abort', () =>
          reject(new DOMException('Request superseded', 'AbortError')),
        );
        asks.push({ body, signal, stream, begin: () => resolve(stream), fail: reject });
      }),
    chatThread: (id) =>
      new Promise((resolve, reject) => {
        loads.push({ id, resolve, reject });
      }),
    threadsChanged,
  });
});

describe('ChatStore', () => {
  it('streams a full answer into the turns', async () => {
    const ask = await askAndSave();
    expect(ask.body).toEqual({ thread_id: null, question: 'What is for lunch?' });
    expect(chat.threadId).toBe(7);
    expect(chat.streaming).toBe(true);
    ask.stream.push({ type: 'tool', label: 'Mensa' }, { type: 'text', text: 'Pasta' });
    await flush();
    expect(chat.view.pending?.text).toBe('Pasta');
    ask.stream.push({ type: 'done' });
    await flush();
    expect(chat.streaming).toBe(false);
    expect(chat.view.pending).toBeNull();
    expect(chat.view.turns.map((t) => [t.role, t.text])).toEqual([
      ['user', 'What is for lunch?'],
      ['assistant', 'Pasta'],
    ]);
    // Once for the new thread, once for the finished answer.
    expect(threadsChanged).toHaveBeenCalledTimes(2);
  });

  it('asks in the open thread', async () => {
    const first = await askAndSave();
    first.stream.push({ type: 'done' });
    await flush();
    chat.ask('And tomorrow?');
    expect(lastAsk().body).toEqual({ thread_id: 7, question: 'And tomorrow?' });
  });

  it('stop: aborts the request, keeps the question and drops the partial answer', async () => {
    const ask = await askAndSave();
    ask.stream.push({ type: 'text', text: 'Pas' });
    await flush();
    chat.stop();
    expect(ask.signal.aborted).toBe(true);
    expect(chat.streaming).toBe(false);
    expect(chat.view.pending).toBeNull();
    expect(chat.view.turns).toEqual([
      expect.objectContaining({ role: 'user', text: 'What is for lunch?' }),
    ]);
    ask.stream.push({ type: 'text', text: 'ta' }, { type: 'done' });
    await flush();
    expect(chat.view.turns).toHaveLength(1);
  });

  it('stop before the answer begins is silent', async () => {
    chat.ask('What is for lunch?');
    chat.stop();
    await flush();
    expect(lastAsk().signal.aborted).toBe(true);
    expect(chat.errorStatus).toBeNull();
    expect(chat.view.pending).toBeNull();
  });

  it('shows an error that arrives mid-stream, with the partial answer', async () => {
    const ask = await askAndSave();
    ask.stream.push(
      { type: 'text', text: 'Pas' },
      { type: 'error', message: 'Claude is overloaded.' },
      { type: 'done' },
    );
    await flush();
    expect(chat.streaming).toBe(false);
    expect(chat.view.pending).toMatchObject({ text: 'Pas', error: 'Claude is overloaded.' });
    expect(chat.errorStatus).toBeNull();
  });

  it('retry: asks the failed question again in its thread', async () => {
    expect(chat.retry()).toBe(false);
    const ask = await askAndSave();
    ask.stream.push({ type: 'error', message: 'Claude is overloaded.' }, { type: 'done' });
    await flush();
    expect(chat.retry()).toBe(true);
    expect(asks).toHaveLength(2);
    expect(lastAsk().body).toEqual({ thread_id: 7, question: 'What is for lunch?' });
    expect(chat.streaming).toBe(true);
    expect(chat.view.pending?.error).toBeNull();
  });

  it('a failure before the answer begins (409): the question stays with the error', async () => {
    chat.ask('What is for lunch?');
    lastAsk().fail(new ApiError('Claude is answering another question.', 409));
    await flush();
    expect(chat.errorStatus).toBe(409);
    expect(chat.streaming).toBe(false);
    expect(chat.view.pending).toMatchObject({
      question: 'What is for lunch?',
      error: 'Claude is answering another question.',
    });
    expect(chat.retry()).toBe(true);
    expect(chat.errorStatus).toBeNull();
  });

  it('refuses a second question while an answer is being written', async () => {
    await askAndSave();
    expect(chat.ask('Another one')).toBe(false);
    expect(asks).toHaveLength(1);
    expect(chat.view.pending?.question).toBe('What is for lunch?');
  });

  it('onThread: tells the handlers the id once, while the answer keeps streaming', async () => {
    const handler = vi.fn<(id: number) => void>();
    const other = vi.fn<(id: number) => void>();
    chat.onThread(handler);
    chat.onThread(other)();
    const ask = await askAndSave();
    ask.stream.push({ type: 'text', text: 'Pasta' }, { type: 'done' });
    await flush();
    expect(handler).toHaveBeenCalledOnce();
    expect(handler).toHaveBeenCalledWith(7);
    expect(other).not.toHaveBeenCalled();
  });

  it('load: opens a thread', async () => {
    const opened = chat.load(8);
    loads[0]?.resolve(thread(8));
    await opened;
    expect(chat.view).toEqual({
      threadId: 8,
      title: 'Thread 8',
      turns: thread(8).turns,
      pending: null,
    });
  });

  it('load: reports a failure', async () => {
    const opened = chat.load(8);
    loads[0]?.reject(new ApiError('JKU Hub does not know this item (404).', 404));
    await opened;
    expect(chat.loadError).toEqual({
      status: 404,
      message: 'JKU Hub does not know this item (404).',
    });
  });

  it('load of the thread being answered fetches nothing', async () => {
    const ask = await askAndSave();
    await chat.load(7);
    expect(loads).toHaveLength(0);
    expect(ask.signal.aborted).toBe(false);
    expect(chat.streaming).toBe(true);
  });

  it('load of another thread stops the answer first', async () => {
    const ask = await askAndSave();
    const opened = chat.load(8);
    expect(ask.signal.aborted).toBe(true);
    expect(loads.map((l) => l.id)).toEqual([8]);
    loads[0]?.resolve(thread(8));
    await opened;
    expect(chat.threadId).toBe(8);
    expect(chat.streaming).toBe(false);
  });

  it('load of another thread marks the question as stopped, like Stop', async () => {
    await askAndSave();
    const opened = chat.load(8);
    loads[0]?.resolve(thread(8));
    await opened;
    expect(isStopped(7, 0)).toBe(true);
    expect(isStopped(8, 0)).toBe(false);
  });

  it('a stopped question is still stopped when the thread is loaded again from JKU Hub', async () => {
    await askAndSave();
    chat.stop();
    expect(isStopped(7, 0)).toBe(true);
    const opened = chat.load(7);
    // The server's own time for the question, not the one the client noted.
    loads[0]?.resolve({
      id: 7,
      title: 'Lunch',
      turns: [{ role: 'user', text: 'What is for lunch?', at: '2030-11-26T09:00:01+01:00' }],
    });
    await opened;
    expect(chat.view.turns).toHaveLength(1);
    expect(isStopped(7, 0)).toBe(true);
  });

  it('remembers which of the questions was stopped', async () => {
    const first = await askAndSave();
    first.stream.push({ type: 'done' });
    await flush();
    chat.ask('And tomorrow?');
    chat.stop();
    expect(isStopped(7, 0)).toBe(false);
    expect(isStopped(7, 1)).toBe(true);
  });

  it('ignores a load that finishes after a newer one began', async () => {
    const first = chat.load(7);
    const second = chat.load(8);
    loads[1]?.resolve(thread(8));
    await second;
    loads[0]?.resolve(thread(7));
    await first;
    expect(chat.threadId).toBe(8);
  });

  it('ignores a load that finishes after a question was asked', async () => {
    const opened = chat.load(7);
    chat.ask('What is for lunch?');
    loads[0]?.reject(new ApiError('Offline', 0));
    await opened;
    expect(chat.loadError).toBeNull();
    expect(chat.streaming).toBe(true);
  });

  it('clear: stops the answer and starts a new chat', async () => {
    const ask = await askAndSave();
    chat.clear();
    expect(ask.signal.aborted).toBe(true);
    expect(chat.view).toEqual(EMPTY_CHAT);
  });
});

describe('ChatThreadsStore', () => {
  const info = (id: number): ChatThreadInfo => ({
    id,
    title: `Thread ${id}`,
    updated_at: '2030-11-27T10:00:00+01:00',
  });

  let list: ChatThreadInfo[];
  let deleted: number[];
  let threads: ChatThreadsStore;

  beforeEach(async () => {
    list = [info(7), info(8)];
    deleted = [];
    threads = new ChatThreadsStore({
      chatThreads: () => Promise.resolve([...list]),
      deleteChatThread: (id) => {
        deleted.push(id);
        list = list.filter((t) => t.id !== id);
        return Promise.resolve();
      },
      chat,
    });
    await threads.refresh();
    const opened = chat.load(7);
    loads[0]?.resolve(thread(7));
    await opened;
  });

  it('deleting the open thread clears the chat', async () => {
    await threads.deleteThread(7);
    expect(deleted).toEqual([7]);
    expect(chat.view).toEqual(EMPTY_CHAT);
    expect(threads.list.map((t) => t.id)).toEqual([8]);
  });

  it('deleting another thread leaves the chat open', async () => {
    await threads.deleteThread(8);
    expect(chat.threadId).toBe(7);
    expect(threads.list.map((t) => t.id)).toEqual([7]);
  });

  it('a failed delete rejects and changes nothing', async () => {
    threads = new ChatThreadsStore({
      chatThreads: () => Promise.resolve([...list]),
      deleteChatThread: () => Promise.reject(new ApiError('Offline', 0)),
      chat,
    });
    await expect(threads.deleteThread(7)).rejects.toThrow('Offline');
    expect(chat.threadId).toBe(7);
  });
});
