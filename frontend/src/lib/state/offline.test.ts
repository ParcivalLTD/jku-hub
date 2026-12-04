import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { offline } from './offline.svelte';

const NOW = Date.parse('2030-11-27T10:00:00Z');
const back = vi.fn();

beforeEach(() => {
  vi.useFakeTimers({ now: NOW });
  offline.onBack(back);
  offline.note({ method: 'GET', path: '/api/connectors', savedAt: null });
  offline.forgetTimes();
  back.mockReset();
});

afterEach(() => {
  vi.useRealTimers();
});

describe('offline', () => {
  it('is off while answers come from the network', () => {
    offline.note({ method: 'GET', path: '/api/today', savedAt: null });
    expect(offline.active).toBe(false);
    expect(offline.since).toBe(NOW);
  });

  it('says how old the oldest data on screen is', () => {
    offline.note({ method: 'GET', path: '/api/planner', savedAt: null });
    offline.note({ method: 'GET', path: '/api/today', savedAt: '2030-11-26T08:00:00Z' });
    offline.note({ method: 'GET', path: '/api/timer', savedAt: '2030-11-27T09:00:00Z' });
    expect(offline.active).toBe(true);
    expect(offline.since).toBe(Date.parse('2030-11-26T08:00:00Z'));
  });

  it('notices once when JKU Hub answers again', () => {
    offline.note({ method: 'GET', path: '/api/today', savedAt: '2030-11-26T08:00:00Z' });
    offline.note({ method: 'POST', path: '/api/visit', savedAt: null });
    offline.note({ method: 'GET', path: '/api/today', savedAt: null });
    expect(offline.active).toBe(false);
    expect(back).toHaveBeenCalledOnce();
  });

  it('counts only the answers of the page on screen', () => {
    offline.note({ method: 'GET', path: '/api/week', savedAt: '2030-11-20T08:00:00Z' });
    offline.forgetTimes();
    offline.note({ method: 'GET', path: '/api/today', savedAt: '2030-11-26T08:00:00Z' });
    expect(offline.since).toBe(Date.parse('2030-11-26T08:00:00Z'));
  });
});
