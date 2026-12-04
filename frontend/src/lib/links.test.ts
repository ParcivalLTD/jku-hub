import { describe, expect, it } from 'vitest';
import { courseParam, externalUrl, KUSSS_EXAMS_URL, safeNext } from './links';

describe('externalUrl', () => {
  it.each(['https://example.org/a?b=c#d', 'http://example.org/'])('lets %s through', (url) => {
    expect(externalUrl(url)).toBe(url);
  });

  it.each([
    'javascript:alert(1)',
    ' JavaScript:alert(1)',
    'java\nscript:alert(1)',
    'data:text/html,<script>alert(1)</script>',
    'vbscript:x',
    'file:///etc/passwd',
    '/relative',
    'not a url',
    '',
    null,
    undefined,
  ])('rejects %j', (url) => {
    expect(externalUrl(url)).toBeNull();
  });
});

describe('safeNext', () => {
  it.each(['/', '/week?start=2026-11-30', '/deadlines'])('keeps %s', (next) => {
    expect(safeNext(next)).toBe(next);
  });

  it.each([
    null,
    '',
    '//evil.example',
    '/\\evil.example',
    '/\t/evil.example',
    'https://evil.example',
    'javascript:alert(1)',
    'week',
    '/login',
    '/login?next=/login',
  ])('replaces %j with the start page', (next) => {
    expect(safeNext(next)).toBe('/');
  });
});

describe('KUSSS_EXAMS_URL', () => {
  it('is an official KUSSS page', () => {
    const url = new URL(KUSSS_EXAMS_URL);
    expect([url.protocol, url.host]).toEqual(['https:', 'www.kusss.jku.at']);
  });
});

describe('courseParam', () => {
  it('leaves a normal key as it is', () => {
    expect(courseParam('2030W-123.456')).toBe('2030W-123.456');
  });

  it('encodes anything that would end the path', () => {
    expect(courseParam('2030W-1?x=1#y')).toBe('2030W-1%3Fx%3D1%23y');
    expect(courseParam('2030W-<b>%')).toBe('2030W-%3Cb%3E%25');
  });

  it.each([null, undefined, '', '.', '..', '/login', 'a/b', 'a\\b', 'a b', '\ud800'])(
    'links nothing for %j',
    (key) => {
      expect(courseParam(key)).toBeNull();
    },
  );
});
