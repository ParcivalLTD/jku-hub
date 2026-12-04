import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { api, ApiError } from '../api/client';
import type { SearchHit } from '../api/types';
import { DEBOUNCE_MS } from '../search';
import { Search } from './search.svelte';

interface Call {
  query: string;
  signal: AbortSignal | undefined;
  resolve: (hits: SearchHit[]) => void;
  reject: (error: unknown) => void;
}

const calls: Call[] = [];
let search: Search;

const hit = (id: number): SearchHit => ({
  kind: 'course',
  id,
  title: `Course ${id}`,
  subtitle: '',
  course_key: null,
  url: null,
});

const ids = (): number[] => search.groups.flatMap((g) => g.hits.map((h) => h.hit.id));
const settle = (): Promise<void> => vi.advanceTimersByTimeAsync(0).then(() => undefined);

beforeEach(() => {
  vi.useFakeTimers();
  calls.length = 0;
  search = new Search();
  vi.spyOn(api, 'search').mockImplementation(
    (query, signal) =>
      new Promise((resolve, reject) => {
        calls.push({ query, signal, resolve, reject });
      }),
  );
});

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

describe('Search', () => {
  it('asks once, after typing has paused', async () => {
    for (const text of ['a', 'al', 'alg', 'algo']) {
      search.type(text);
      await vi.advanceTimersByTimeAsync(DEBOUNCE_MS - 1);
    }
    expect(calls).toHaveLength(0);
    expect(search.waiting).toBe(true);
    await vi.advanceTimersByTimeAsync(1);
    expect(calls.map((c) => c.query)).toEqual(['algo']);
    calls[0]?.resolve([hit(1)]);
    await settle();
    expect(ids()).toEqual([1]);
    expect(search.waiting).toBe(false);
  });

  it('asks nothing for less than two characters', async () => {
    search.type(' a ');
    await vi.advanceTimersByTimeAsync(10 * DEBOUNCE_MS);
    expect(calls).toHaveLength(0);
    expect(search.expanded).toBe(false);
    expect(search.waiting).toBe(false);
  });

  it('cancels the request for an older text and ignores its late answer', async () => {
    search.type('alg');
    await vi.advanceTimersByTimeAsync(DEBOUNCE_MS);
    search.type('algo');
    expect(calls[0]?.signal?.aborted).toBe(true);
    await vi.advanceTimersByTimeAsync(DEBOUNCE_MS);
    calls[1]?.resolve([hit(2)]);
    await settle();
    calls[0]?.resolve([hit(1)]);
    await settle();
    expect(ids()).toEqual([2]);
  });

  it('does not stop waiting because of an answer to an older text', async () => {
    search.type('alg');
    await vi.advanceTimersByTimeAsync(DEBOUNCE_MS);
    search.type('algo');
    calls[0]?.resolve([hit(1)]);
    await settle();
    expect(search.waiting).toBe(true);
    expect(ids()).toEqual([]);
  });

  it('forgets everything when the field is emptied, also a running request', async () => {
    search.type('algo');
    await vi.advanceTimersByTimeAsync(DEBOUNCE_MS);
    calls[0]?.resolve([hit(1)]);
    await settle();
    search.type('algor');
    await vi.advanceTimersByTimeAsync(DEBOUNCE_MS);
    search.clear();
    expect(calls[1]?.signal?.aborted).toBe(true);
    calls[1]?.resolve([hit(2)]);
    await settle();
    expect(ids()).toEqual([]);
    expect(search.expanded).toBe(false);
  });

  it('shows an error instead of older hits, and recovers', async () => {
    search.type('algo');
    await vi.advanceTimersByTimeAsync(DEBOUNCE_MS);
    calls[0]?.resolve([hit(1)]);
    await settle();
    search.type('algor');
    await vi.advanceTimersByTimeAsync(DEBOUNCE_MS);
    calls[1]?.reject(new ApiError('the index is broken', 500));
    await settle();
    expect(search.error).toBe('the index is broken');
    expect(search.count).toBe(0);

    void search.run();
    expect(search.error).toBeNull();
    calls[2]?.resolve([hit(3)]);
    await settle();
    expect(search.error).toBeNull();
    expect(ids()).toEqual([3]);
  });

  it('searches at once on Enter, and only once', async () => {
    search.type('algo');
    void search.run();
    await vi.advanceTimersByTimeAsync(10 * DEBOUNCE_MS);
    expect(calls).toHaveLength(1);
  });

  it('walks through the options and starts over with every new text and answer', async () => {
    search.type('algo');
    await vi.advanceTimersByTimeAsync(DEBOUNCE_MS);
    calls[0]?.resolve([hit(1), hit(2)]);
    await settle();
    expect(search.active).toBe(-1);
    search.move(1);
    search.move(1);
    expect(search.active).toBe(1);
    search.type('algor');
    expect(search.active).toBe(-1);
    await vi.advanceTimersByTimeAsync(DEBOUNCE_MS);
    search.move(-1);
    expect(search.active).toBe(1);
    calls[1]?.resolve([hit(3)]);
    await settle();
    expect(search.active).toBe(-1);
  });

  it('opens again with an arrow key after it was closed', async () => {
    search.type('algo');
    await vi.advanceTimersByTimeAsync(DEBOUNCE_MS);
    calls[0]?.resolve([hit(1)]);
    await settle();
    search.close();
    expect(search.expanded).toBe(false);
    search.move(1);
    expect(search.expanded).toBe(true);
    expect(search.active).toBe(0);
  });
});
