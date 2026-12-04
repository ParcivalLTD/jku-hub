import { describe, expect, it } from 'vitest';
import type { Connector } from './api/types';
import {
  failedLoginSince,
  finishedSince,
  HEALTH_HELP,
  HEALTH_LABEL,
  healthHelp,
  healthLabel,
  levelOf,
  needsLogin,
  summarize,
} from './health';

const BASE: Connector = {
  name: 'jku',
  label: 'JKU (KUSSS)',
  health: 'ok',
  last_success_at: '2026-11-27T08:00:00Z',
  last_error: null,
  last_error_at: null,
  next_run_at: null,
  running: false,
};

function makeConnector(overrides: Partial<Connector> = {}): Connector {
  return { ...BASE, ...overrides };
}

const OK = makeConnector();
const NEVER_RUN = makeConnector({ name: 'moodle', health: 'never_run', last_success_at: null });
const DEGRADED = makeConnector({ name: 'news', health: 'degraded' });
const BROKEN = makeConnector({ name: 'forum', health: 'broken' });
const AUTH = makeConnector({ name: 'kusss', health: 'auth_required' });

describe('HEALTH_LABEL and healthLabel', () => {
  it('labels each health state', () => {
    expect(HEALTH_LABEL.ok).toBe('Working');
    expect(HEALTH_LABEL.degraded).toBe('Working with problems');
    expect(HEALTH_LABEL.auth_required).toBe('JKU login needed');
    expect(HEALTH_LABEL.broken).toBe('Not working');
    expect(HEALTH_LABEL.never_run).toBe('Not synced yet');
  });

  it('returns Unknown state for an unknown health value', () => {
    expect(healthLabel('ok')).toBe('Working');
    expect(healthLabel('nonsense')).toBe('Unknown state');
  });
});

describe('HEALTH_HELP and healthHelp', () => {
  it('explains each state', () => {
    expect(HEALTH_HELP.ok).toBe('The last sync succeeded.');
    expect(HEALTH_HELP.auth_required).toBe(
      'The JKU session has expired. Data stays as it was until you log in again.',
    );
  });

  it('returns a generic line for an unknown state', () => {
    expect(healthHelp('ok')).toBe('The last sync succeeded.');
    expect(healthHelp('nonsense')).toBe('JKU Hub reported an unknown state.');
  });
});

describe('levelOf', () => {
  it('maps each state to a level', () => {
    expect(levelOf('ok')).toBe('good');
    expect(levelOf('never_run')).toBe('info');
    expect(levelOf('degraded')).toBe('warn');
    expect(levelOf('broken')).toBe('bad');
    expect(levelOf('auth_required')).toBe('bad');
  });

  it('treats an unknown state as bad', () => {
    expect(levelOf('nonsense')).toBe('bad');
  });
});

describe('summarize', () => {
  it('reports no sources for an empty list', () => {
    expect(summarize([])).toEqual({ level: 'info', text: 'No sources' });
  });

  it('reports all sources OK when every one is ok', () => {
    expect(summarize([OK, makeConnector({ name: 'other' })])).toEqual({
      level: 'good',
      text: 'All sources OK',
    });
  });

  it('counts sources that were never synced', () => {
    expect(summarize([OK, NEVER_RUN])).toEqual({ level: 'info', text: '1 source not synced yet' });
    expect(summarize([NEVER_RUN, makeConnector({ name: 'x', health: 'never_run' })])).toEqual({
      level: 'info',
      text: '2 sources not synced yet',
    });
  });

  it('counts sources with problems', () => {
    expect(summarize([DEGRADED, OK])).toEqual({ level: 'warn', text: '1 source with problems' });
  });

  it('reports the worst state: broken beats degraded', () => {
    expect(summarize([BROKEN, DEGRADED])).toEqual({ level: 'bad', text: '1 source not working' });
    expect(summarize([BROKEN, makeConnector({ name: 'x', health: 'broken' }), OK])).toEqual({
      level: 'bad',
      text: '2 sources not working',
    });
  });

  it('reports a login requirement ahead of broken sources', () => {
    expect(summarize([AUTH, BROKEN])).toEqual({ level: 'bad', text: 'JKU login needed' });
  });

  it('says Syncing while any source is running', () => {
    expect(summarize([makeConnector({ running: true }), OK])).toEqual({
      level: 'good',
      text: 'Syncing…',
    });
    expect(summarize([makeConnector({ health: 'broken', running: true }), OK])).toEqual({
      level: 'bad',
      text: 'Syncing…',
    });
  });
});

describe('needsLogin', () => {
  it('is false when no source needs a login', () => {
    expect(needsLogin([OK, DEGRADED])).toBe(false);
    expect(needsLogin([])).toBe(false);
  });

  it('is true when a source needs a login', () => {
    expect(needsLogin([OK, AUTH])).toBe(true);
  });
});

describe('finishedSince', () => {
  it('reports a source that stopped running', () => {
    const before = [makeConnector({ running: true })];
    const after = [makeConnector({ running: false })];
    expect(finishedSince(before, after)).toEqual(['jku']);
  });

  it('reports a source whose last success time changed', () => {
    const before = [makeConnector({ name: 'moodle', last_success_at: '2026-11-26T08:00:00Z' })];
    const after = [makeConnector({ name: 'moodle', last_success_at: '2026-11-27T08:00:00Z' })];
    expect(finishedSince(before, after)).toEqual(['moodle']);
  });

  it('reports nothing when nothing changed', () => {
    expect(finishedSince([OK], [makeConnector()])).toEqual([]);
  });

  it('ignores a source that is still running', () => {
    expect(finishedSince([OK], [makeConnector({ running: true })])).toEqual([]);
    const running = makeConnector({ running: true });
    expect(finishedSince([running], [running])).toEqual([]);
  });

  it('ignores a source that appears only in the new list', () => {
    expect(finishedSince([], [makeConnector({ name: 'news' })])).toEqual([]);
  });

  it('ignores a source that disappears from the new list', () => {
    expect(finishedSince([OK], [])).toEqual([]);
  });
});

describe('failedLoginSince', () => {
  const failed = makeConnector({
    health: 'auth_required',
    last_error: 'manual login failed: the login window was closed',
    last_error_at: '2030-01-01T10:00:00Z',
  });

  it('notices a login that failed after we started waiting', () => {
    expect(failedLoginSince(failed, null)).toBe(true);
    expect(failedLoginSince(failed, undefined)).toBe(true);
    expect(failedLoginSince(failed, '2030-01-01T09:00:00Z')).toBe(true);
  });

  it('ignores a failure that was already there', () => {
    expect(failedLoginSince(failed, '2030-01-01T10:00:00Z')).toBe(false);
  });

  it('ignores other errors and no error', () => {
    const other = { ...failed, last_error: 'the Moodle session has expired' };
    expect(failedLoginSince(other, null)).toBe(false);
    expect(failedLoginSince({ ...failed, last_error: null }, null)).toBe(false);
  });
});
