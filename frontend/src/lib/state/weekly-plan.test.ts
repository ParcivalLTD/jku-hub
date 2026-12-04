import { describe, expect, it, vi } from 'vitest';
import { ApiError } from '../api/client';
import type { WeeklyPlan } from '../api/types';
import { WeeklyPlanner } from './weekly-plan.svelte';

const PLAN: WeeklyPlan = {
  text: 'Mo: Übungsblatt 5',
  model: 'local-8b',
  generated_at: '2030-11-27T10:00:00+01:00',
  week_start: '2030-11-25',
};

function pending() {
  let resolve: (plan: WeeklyPlan) => void = () => {};
  let reject: (error: unknown) => void = () => {};
  const promise = new Promise<WeeklyPlan>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

describe('WeeklyPlanner', () => {
  it('asks for the given week and keeps the plan', async () => {
    const fetch = vi.fn().mockResolvedValue(PLAN);
    const planner = new WeeklyPlanner(fetch);
    const running = planner.generate('2030-11-25');
    expect(planner.busy).toBe(true);
    await running;
    expect(fetch).toHaveBeenCalledWith('2030-11-25', expect.any(AbortSignal));
    expect(planner.plan).toEqual(PLAN);
    expect(planner.busy).toBe(false);
    expect(planner.error).toBeNull();
  });

  it.each([
    [409, 'AI is off'],
    [503, 'the local model is unreachable'],
    [0, 'JKU Hub did not answer in time.'],
  ])('reports a %s with its status and keeps the plan it had', async (status, message) => {
    const fetch = vi
      .fn()
      .mockResolvedValueOnce(PLAN)
      .mockRejectedValueOnce(new ApiError(message, status));
    const planner = new WeeklyPlanner(fetch);
    await planner.generate('2030-11-25');
    await planner.generate('2030-11-25');
    expect(planner.error).toBe(message);
    expect(planner.errorStatus).toBe(status);
    expect(planner.plan).toEqual(PLAN);
    expect(planner.busy).toBe(false);
  });

  it('clears an old error when it tries again', async () => {
    const fetch = vi
      .fn()
      .mockRejectedValueOnce(new ApiError('down', 503))
      .mockResolvedValueOnce(PLAN);
    const planner = new WeeklyPlanner(fetch);
    await planner.generate('2030-11-25');
    expect(planner.errorStatus).toBe(503);
    const again = planner.generate('2030-11-25');
    expect(planner.error).toBeNull();
    expect(planner.errorStatus).toBeNull();
    await again;
    expect(planner.plan).toEqual(PLAN);
  });

  it('stays silent on a 401, which leads to the login', async () => {
    const planner = new WeeklyPlanner(vi.fn().mockRejectedValue(new ApiError('no', 401)));
    await planner.generate('2030-11-25');
    expect(planner.error).toBeNull();
    expect(planner.busy).toBe(false);
  });

  it('ignores the answer it stopped waiting for', async () => {
    const first = pending();
    const fetch = vi.fn().mockReturnValueOnce(first.promise);
    const planner = new WeeklyPlanner(fetch);
    const running = planner.generate('2030-11-25');
    planner.cancel();
    expect(planner.busy).toBe(false);
    expect((fetch.mock.calls[0] as [string, AbortSignal])[1].aborted).toBe(true);
    first.resolve(PLAN);
    await running;
    expect(planner.plan).toBeNull();
    expect(planner.error).toBeNull();
  });

  it('only shows the newest of two requests', async () => {
    const first = pending();
    const second = pending();
    const fetch = vi.fn().mockReturnValueOnce(first.promise).mockReturnValueOnce(second.promise);
    const planner = new WeeklyPlanner(fetch);
    const one = planner.generate('2030-11-25');
    const two = planner.generate('2030-12-02');
    first.reject(new DOMException('aborted', 'AbortError'));
    await one;
    expect(planner.busy).toBe(true);
    expect(planner.error).toBeNull();
    second.resolve({ ...PLAN, week_start: '2030-12-02' });
    await two;
    expect(planner.plan?.week_start).toBe('2030-12-02');
    expect(planner.busy).toBe(false);
  });
});
