import { describe, expect, it } from 'vitest';
import type { AiSettings, NotificationSettings } from './api/types';
import {
  aiState,
  feedLink,
  isLoopback,
  notificationState,
  ntfyTarget,
  PLAN_LABEL,
  planFailure,
  planText,
  testFailure,
} from './settings';

const ORIGIN = 'http://127.0.0.1:8321';

describe('feedLink', () => {
  it('is this page’s origin and the path', () => {
    expect(feedLink(ORIGIN, '/feed/Ab3_x-9.ics')).toBe('http://127.0.0.1:8321/feed/Ab3_x-9.ics');
    expect(feedLink('https://hub.example.org', '/feed/s.ics')).toBe(
      'https://hub.example.org/feed/s.ics',
    );
  });

  it('is null without a path', () => {
    expect(feedLink(ORIGIN, null)).toBeNull();
    expect(feedLink(ORIGIN, undefined)).toBeNull();
    expect(feedLink(ORIGIN, '')).toBeNull();
  });

  it.each([
    '//evil.example/feed/x.ics',
    'https://evil.example/feed/x.ics',
    'javascript:alert(1)',
    '/feed/../api/settings',
    '/feed/..',
    '/feed/a/b.ics',
    '/feed/x.ics?token=1',
    '/feed/x.ics#a',
    '/feed/',
    '/api/settings',
    'feed/x.ics',
    '/feed/x y.ics',
    '/feed/\\evil.example',
    '/feed/<script>.ics',
  ])('never leads anywhere else: %s', (path) => {
    expect(feedLink(ORIGIN, path)).toBeNull();
  });
});

describe('isLoopback', () => {
  it.each(['localhost', 'LOCALHOST', 'hub.localhost', '127.0.0.1', '127.1.2.3', '[::1]', '::1'])(
    '%s is only this computer',
    (host) => {
      expect(isLoopback(host)).toBe(true);
    },
  );

  it.each(['192.168.1.20', 'hub.example.org', '10.0.0.1', 'localhost.example.org', '128.0.0.1'])(
    '%s may be reachable from a phone',
    (host) => {
      expect(isLoopback(host)).toBe(false);
    },
  );
});

describe('ntfyTarget', () => {
  it('splits host and topic as the API sends them', () => {
    expect(ntfyTarget('ntfy.example.org/jkuhub-7f3a…')).toEqual({
      host: 'ntfy.example.org',
      topic: 'jkuhub-7f3a…',
    });
  });

  it('never shows a scheme, a user, a token or a query', () => {
    expect(
      ntfyTarget('https://user:tk_secret@ntfy.example.org:8443/jkuhub-1/extra?auth=tk_x#y'),
    ).toEqual({ host: 'ntfy.example.org:8443', topic: 'jkuhub-1' });
    expect(ntfyTarget('tk_a@b@ntfy.example.org/t')).toEqual({
      host: 'ntfy.example.org',
      topic: 't',
    });
  });

  it('drops a query or fragment right after the topic or the host', () => {
    expect(ntfyTarget('ntfy.example.org/jkuhub-1?auth=tk_x')).toEqual({
      host: 'ntfy.example.org',
      topic: 'jkuhub-1',
    });
    expect(ntfyTarget('ntfy.example.org#tk_x')).toEqual({ host: 'ntfy.example.org', topic: '' });
  });

  it('copes with a host alone and with nothing', () => {
    expect(ntfyTarget('ntfy.example.org')).toEqual({ host: 'ntfy.example.org', topic: '' });
    expect(ntfyTarget('ntfy.example.org/')).toEqual({ host: 'ntfy.example.org', topic: '' });
    expect(ntfyTarget(null)).toBeNull();
    expect(ntfyTarget('  ')).toBeNull();
    expect(ntfyTarget('https://')).toBeNull();
    expect(ntfyTarget('user@/topic')).toBeNull();
  });
});

const NOTIFY: NotificationSettings = {
  configured: true,
  target: 'ntfy.example.org/t',
  details: false,
  last_sent_at: null,
  last_error: null,
  refused: null,
};

describe('notificationState', () => {
  it('is off when nothing is configured, whatever else is there', () => {
    expect(notificationState({ ...NOTIFY, configured: false, refused: 'x' })).toEqual({
      level: 'off',
      text: 'Off',
    });
  });

  it('puts a refusal before an error', () => {
    expect(notificationState({ ...NOTIFY, refused: 'public', last_error: 'x' }).level).toBe('bad');
    expect(notificationState({ ...NOTIFY, last_error: 'timeout' })).toEqual({
      level: 'warn',
      text: 'On, the last message failed',
    });
    expect(notificationState(NOTIFY)).toEqual({ level: 'good', text: 'On' });
  });
});

describe('aiState', () => {
  const AI: AiSettings = { enabled: true, model: 'm', reachable: true };

  it.each([
    [{ ...AI, enabled: false, reachable: null }, 'off', 'Off'],
    [{ ...AI, enabled: false, reachable: false }, 'off', 'Off'],
    [AI, 'good', 'On'],
    [{ ...AI, reachable: false }, 'bad', 'On, the model cannot be reached'],
    [{ ...AI, reachable: null }, 'good', 'On, not checked yet'],
  ])('%j is %s', (ai, level, text) => {
    expect(aiState(ai)).toEqual({ level, text });
  });
});

describe('failures', () => {
  it('explain a weekly plan that AI being off or an absent model prevented', () => {
    expect(planFailure(409).title).toBe('AI is off.');
    expect(planFailure(503).title).toBe('The local model cannot be reached.');
    expect(planFailure(500)).toEqual({ title: 'No plan was made.', note: '' });
    expect(planFailure(null).title).toBe('No plan was made.');
  });

  it('explain a test message that was not sent', () => {
    expect(testFailure(409)).toContain('not configured');
    expect(testFailure(502)).toContain('ntfy server');
    expect(testFailure(0)).toBe('Not sent.');
  });
});

describe('planText', () => {
  it('keeps the text as it is, HTML and Markdown included', () => {
    const text = '**Mo**: <img src=x onerror=alert(1)> [x](javascript:alert(1))';
    expect(planText(text)).toBe(text);
  });

  it('tidies line ends, blank lines and trailing spaces', () => {
    expect(planText('\r\n  Mo: A  \r\nDi: B\r\r\r\n\nMi: C\t\n\n')).toBe('Mo: A\nDi: B\n\nMi: C');
  });

  it('removes control and direction characters', () => {
    expect(planText('a\u0000b\u0007c\u202ed\u2066e\u009bf\tg')).toBe('abcdef\tg');
  });

  it('is labelled as a local model’s guess', () => {
    expect(PLAN_LABEL).toBe('Generated by a local model, may be wrong');
  });
});
