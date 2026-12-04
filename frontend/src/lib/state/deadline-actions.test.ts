import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { api, ApiError } from '../api/client';
import type { Deadline, DeadlinePatch } from '../api/types';
import { DeadlineActions } from './deadline-actions.svelte';

const ITEM: Deadline = {
  id: 1,
  title: 'Übungsblatt 1',
  module: 'assign',
  course_name: null,
  lva_nrs: [],
  due: '2026-12-04T10:00:00+01:00',
  url: null,
  done: false,
  hidden: false,
  overdue: false,
  moodle_open: true,
  first_seen_at: '2026-11-20T08:00:00+01:00',
  source: 'test',
  course_key: null,
};

interface Call {
  patch: DeadlinePatch;
  resolve: (saved: Deadline) => void;
  reject: (error: unknown) => void;
}

const calls: Call[] = [];
let server: Deadline[];
let actions: DeadlineActions;

const shown = (): Deadline | undefined => actions.overlay(server)[0];

beforeEach(() => {
  calls.length = 0;
  server = [ITEM];
  actions = new DeadlineActions((saved) => {
    server = [saved];
  });
  vi.spyOn(api, 'patchDeadline').mockImplementation(
    (_id, patch) =>
      new Promise((resolve, reject) => {
        calls.push({ patch, resolve, reject });
      }),
  );
});

afterEach(() => {
  vi.restoreAllMocks();
});

const flush = (): Promise<void> => new Promise((resolve) => setTimeout(resolve));

describe('DeadlineActions', () => {
  it('shows the change at once and keeps it when the server agrees', async () => {
    const done = actions.patch(ITEM, { done: true });
    expect(shown()?.done).toBe(true);
    expect(actions.isSaving(1)).toBe(true);
    await flush();
    calls[0]?.resolve({ ...ITEM, done: true });
    await done;
    expect(shown()?.done).toBe(true);
    expect(actions.isSaving(1)).toBe(false);
    expect(actions.failures.size).toBe(0);
  });

  it('rolls back and reports a failure', async () => {
    const done = actions.patch(ITEM, { done: true });
    await flush();
    calls[0]?.reject(new ApiError('disk full', 500));
    await done;
    expect(shown()?.done).toBe(false);
    expect(actions.failures.get(1)).toEqual({
      message: 'disk full',
      title: 'Übungsblatt 1',
      patch: { done: true },
    });
  });

  it('forgets the failure when the change is tried again', async () => {
    const first = actions.patch(ITEM, { done: true });
    await flush();
    calls[0]?.reject(new ApiError('disk full', 500));
    await first;
    void actions.patch(ITEM, { done: true });
    expect(actions.failures.size).toBe(0);
    expect(shown()?.done).toBe(true);
  });

  it('does not report a lost session, which leads to the login instead', async () => {
    const done = actions.patch(ITEM, { done: true });
    await flush();
    calls[0]?.reject(new ApiError('not authenticated', 401));
    await done;
    expect(shown()?.done).toBe(false);
    expect(actions.failures.size).toBe(0);
  });

  it('sends changes of one deadline one after the other', async () => {
    void actions.patch(ITEM, { done: true });
    const last = actions.patch(ITEM, { done: false });
    await flush();
    expect(calls.map((c) => c.patch)).toEqual([{ done: true }]);
    expect(shown()?.done).toBe(false);
    calls[0]?.resolve({ ...ITEM, done: true });
    await flush();
    expect(calls.map((c) => c.patch)).toEqual([{ done: true }, { done: false }]);
    expect(shown()?.done).toBe(false);
    calls[1]?.resolve({ ...ITEM, done: false });
    await last;
    expect(shown()?.done).toBe(false);
  });

  it('keeps toggled items in place until the list settles, but not while saving', async () => {
    const done = actions.patch(ITEM, { hidden: true });
    actions.settle();
    expect(actions.inPlace.has(1)).toBe(true);
    await flush();
    calls[0]?.resolve({ ...ITEM, hidden: true });
    await done;
    expect(actions.inPlace.has(1)).toBe(true);
    actions.settle();
    expect(actions.inPlace.has(1)).toBe(false);
  });
});
