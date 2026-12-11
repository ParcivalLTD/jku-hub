import { describe, expect, it } from 'vitest';
import {
  apiCacheName,
  cachesToDelete,
  isApiCache,
  isFeedPath,
  isSavedApi,
  oldestOf,
  shellCacheName,
} from './offline';

const ORIGIN = 'http://127.0.0.1:8321';
const url = (path: string): URL => new URL(path, ORIGIN);

describe('isSavedApi', () => {
  it.each(['/api/today', '/api/planner', '/api/week?start=2030-11-25', '/api/rooms/lookup?q=x'])(
    'keeps GET %s',
    (path) => {
      expect(isSavedApi('GET', url(path), ORIGIN)).toBe(true);
    },
  );

  it.each(['/api/session', '/api/health', '/api/search?q=algo', '/api/login'])(
    'never keeps %s',
    (path) => {
      expect(isSavedApi('GET', url(path), ORIGIN)).toBe(false);
    },
  );

  it.each([
    '/api/settings',
    '/api/settings/',
    '/api/settings?x=1',
    '/api/feed/rotate',
    '/api/feed/disable',
    '/api/feed',
    '/api/notifications/test',
    '/api/notifications',
    '/api/chat',
    '/api/chat/threads',
    '/api/chat/threads/7',
    '/api/%63hat/threads',
  ])('never keeps the secret or one-off answer of GET %s', (path) => {
    expect(isSavedApi('GET', url(path), ORIGIN)).toBe(false);
  });

  it('still keeps paths that merely begin like them', () => {
    expect(isSavedApi('GET', url('/api/settingsx'), ORIGIN)).toBe(true);
    expect(isSavedApi('GET', url('/api/chats'), ORIGIN)).toBe(true);
    expect(isSavedApi('GET', url('/api/filesystem'), ORIGIN)).toBe(true);
  });

  it.each([
    '/api/courses/2030W-999.001/files',
    '/api/courses/2030W-999.001/files/',
    '/api/courses/2030W-999.001/files?x=1',
    '/api/courses/2030W-999.001/files/7',
    '/api/courses/a%2Fb/files',
    '/api/courses/%3Cimg%20src%3Dx%3E/files',
    '/api/courses//files',
    '/api/files/stop',
    '/api/files',
    '/api/files/',
  ])('never keeps the Moodle file download answer of GET %s', (path) => {
    expect(isSavedApi('GET', url(path), ORIGIN)).toBe(false);
  });

  it('still keeps the course itself, and paths that only resemble the files', () => {
    expect(isSavedApi('GET', url('/api/courses/2030W-999.001'), ORIGIN)).toBe(true);
    expect(isSavedApi('GET', url('/api/courses/files'), ORIGIN)).toBe(true);
    expect(isSavedApi('GET', url('/api/courses/2030W-999.001/filesx'), ORIGIN)).toBe(true);
    expect(isSavedApi('GET', url('/api/courses'), ORIGIN)).toBe(true);
  });

  it.each([
    '/api/%73ettings',
    '/api/fil%65s/stop',
    '/api/courses/2030W-999.001/%66iles',
    '/api/courses/2030W-999.001/files%2F',
  ])('reads %s as the backend routes it, with its escapes decoded', (path) => {
    expect(isSavedApi('GET', url(path), ORIGIN)).toBe(false);
  });

  it('keeps nothing whose path cannot be decoded', () => {
    expect(isSavedApi('GET', url('/api/courses/%E0%A4%A/files'), ORIGIN)).toBe(false);
    expect(isSavedApi('GET', url('/api/%zz'), ORIGIN)).toBe(false);
  });

  it.each(['POST', 'PATCH', 'DELETE'])('never keeps a %s', (method) => {
    expect(isSavedApi(method, url('/api/planner/items'), ORIGIN)).toBe(false);
  });

  it('keeps nothing of other origins or outside /api', () => {
    expect(isSavedApi('GET', new URL('https://example.org/api/today'), ORIGIN)).toBe(false);
    expect(isSavedApi('GET', url('/apiary'), ORIGIN)).toBe(false);
    expect(isSavedApi('GET', url('/planner'), ORIGIN)).toBe(false);
  });
});

describe('isFeedPath', () => {
  it.each(['/feed', '/feed/abc.ics', '/feed/a/b'])('%s is the calendar feed', (path) => {
    expect(isFeedPath(path)).toBe(true);
  });

  it.each(['/feeds', '/api/feed/rotate', '/', '/settings'])('%s is not', (path) => {
    expect(isFeedPath(path)).toBe(false);
  });
});

describe('cachesToDelete', () => {
  it('keeps this version and the newest older app, drops old answers', () => {
    const names = [
      shellCacheName('1'),
      apiCacheName('1'),
      shellCacheName('2'),
      apiCacheName('2'),
      shellCacheName('3'),
      apiCacheName('3'),
      'someone-else',
    ];
    expect(cachesToDelete(names, '3')).toEqual([
      shellCacheName('1'),
      apiCacheName('1'),
      apiCacheName('2'),
    ]);
  });

  it('deletes nothing on a first install', () => {
    expect(cachesToDelete([shellCacheName('1')], '1')).toEqual([]);
  });

  it('knows its API caches', () => {
    expect(isApiCache(apiCacheName('x'))).toBe(true);
    expect(isApiCache(shellCacheName('x'))).toBe(false);
  });
});

describe('oldestOf', () => {
  it('is the oldest moment, or null', () => {
    expect(oldestOf([30, 10, 20])).toBe(10);
    expect(oldestOf([Number.NaN, 5])).toBe(5);
    expect(oldestOf([])).toBeNull();
  });
});
