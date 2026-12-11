import { describe, expect, it, vi } from 'vitest';
import type { TodayResponse } from '../api/types';
import { TodayStore } from './today.svelte';

const answer = { now: '2030-12-02T09:00:00Z' } as TodayResponse;

describe('TodayStore', () => {
  it('makes one request when the home page and the Today page load at the same time', async () => {
    let resolve: (value: TodayResponse) => void = () => {};
    const fetchToday = vi.fn(() => new Promise<TodayResponse>((done) => (resolve = done)));
    const loaded = vi.fn();
    const store = new TodayStore({ today: fetchToday, loaded });

    const first = store.load();
    const second = store.load();
    resolve(answer);

    expect(await first).toBe(answer);
    expect(await second).toBe(answer);
    expect(fetchToday).toHaveBeenCalledTimes(1);
    expect(loaded).toHaveBeenCalledTimes(1);
    expect(store.resource.data).toBe(answer);
  });

  it('asks again once the previous answer is in', async () => {
    const fetchToday = vi.fn(() => Promise.resolve(answer));
    const store = new TodayStore({ today: fetchToday });
    await store.load();
    await store.load();
    expect(fetchToday).toHaveBeenCalledTimes(2);
  });
});
