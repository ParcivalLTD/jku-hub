import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { apiCacheName, MAX_SAVED_ANSWERS, SAVED_AT_HEADER, shellCacheName } from './offline';
import { createWorker, type WaitUntil } from './sw';

const ORIGIN = 'http://127.0.0.1:8321';
const VERSION = '1700000000000';
const NOW = Date.parse('2030-11-27T09:00:00Z');

const keyOf = (request: RequestInfo | URL): string =>
  typeof request === 'string' ? request : request instanceof URL ? request.href : request.url;

/** Like Cache Storage: a deleted cache disappears by name, but an open handle still works. */
class FakeCache {
  readonly entries = new Map<string, Response>();

  match(request: RequestInfo | URL): Promise<Response | undefined> {
    return Promise.resolve(this.entries.get(keyOf(request))?.clone());
  }

  put(request: RequestInfo | URL, response: Response): Promise<void> {
    this.entries.delete(keyOf(request));
    this.entries.set(keyOf(request), response);
    return Promise.resolve();
  }

  keys(): Promise<Request[]> {
    return Promise.resolve([...this.entries.keys()].map((url) => new Request(url)));
  }

  delete(request: RequestInfo | URL): Promise<boolean> {
    return Promise.resolve(this.entries.delete(keyOf(request)));
  }
}

class FakeStorage {
  readonly caches = new Map<string, FakeCache>();

  open(name: string): Promise<FakeCache> {
    let cache = this.caches.get(name);
    if (!cache) {
      cache = new FakeCache();
      this.caches.set(name, cache);
    }
    return Promise.resolve(cache);
  }

  keys(): Promise<string[]> {
    return Promise.resolve([...this.caches.keys()]);
  }

  delete(name: string): Promise<boolean> {
    return Promise.resolve(this.caches.delete(name));
  }

  async match(request: RequestInfo | URL, options: { cacheName?: string } = {}) {
    const names = options.cacheName ? [options.cacheName] : [...this.caches.keys()];
    for (const name of names) {
      const found = await this.caches.get(name)?.match(request);
      if (found) return found;
    }
    return undefined;
  }

  paths(name: string): string[] {
    return [...(this.caches.get(name)?.entries.keys() ?? [])].map((url) => {
      const parsed = new URL(url);
      return parsed.pathname + parsed.search;
    });
  }
}

let storage: FakeStorage;
const fetchMock = vi.fn<(request: Request) => Promise<Response>>();
let pending: Promise<unknown>[];
const waitUntil: WaitUntil = (promise) => void pending.push(promise);
const settle = (): Promise<unknown> => Promise.all(pending);

function worker() {
  return createWorker({
    caches: storage as unknown as CacheStorage,
    fetch: fetchMock,
    version: VERSION,
    origin: ORIGIN,
    immutable: ['_app/immutable/entry/app.abc.js', '_app/immutable/assets/0.def.css'],
    assets: ['favicon.svg', 'manifest.webmanifest'],
    now: () => NOW,
  });
}

const json = (body: unknown, status = 200, headers: Record<string, string> = {}): Response =>
  new Response(JSON.stringify(body), {
    status,
    headers: {
      'Content-Type': 'application/json',
      Date: 'Wed, 27 Nov 2030 09:00:00 GMT',
      ...headers,
    },
  });

const get = (path: string): Request => new Request(ORIGIN + path);
const API = apiCacheName(VERSION);
const SHELL = shellCacheName(VERSION);

/** Navigations cannot be built with `new Request`, so they are faked. */
const navigation = (path: string): Request =>
  ({ url: ORIGIN + path, method: 'GET', mode: 'navigate' }) as Request;

async function answer(request: Request): Promise<Response> {
  const response = worker().handle(request, waitUntil);
  if (!response) throw new Error('not handled');
  return response;
}

beforeEach(() => {
  storage = new FakeStorage();
  pending = [];
});

afterEach(() => {
  fetchMock.mockReset();
});

describe('API answers', () => {
  it('come from the network and are kept, marked with the time', async () => {
    fetchMock.mockResolvedValueOnce(json({ a: 1 }));
    const response = await answer(get('/api/planner'));
    await settle();
    expect(await response.json()).toEqual({ a: 1 });
    expect(response.headers.get(SAVED_AT_HEADER)).toBeNull();
    const kept = await storage.match(ORIGIN + '/api/planner', { cacheName: API });
    expect(kept?.headers.get(SAVED_AT_HEADER)).toBe(new Date(NOW).toISOString());
    // An old Date header must not reach the page's clock.
    expect(kept?.headers.get('Date')).toBeNull();
  });

  it('come from the kept copy only when the network fails', async () => {
    fetchMock.mockResolvedValueOnce(json({ a: 1 }));
    await answer(get('/api/planner'));
    await settle();
    fetchMock.mockRejectedValueOnce(new TypeError('Failed to fetch'));
    const response = await answer(get('/api/planner'));
    expect(await response.json()).toEqual({ a: 1 });
    expect(response.headers.get(SAVED_AT_HEADER)).toBe(new Date(NOW).toISOString());
  });

  it('fail as before when nothing was kept', async () => {
    fetchMock.mockRejectedValueOnce(new TypeError('Failed to fetch'));
    await expect(answer(get('/api/mensa'))).rejects.toThrow('Failed to fetch');
  });

  it('are not replaced by an error answer, which is not kept either', async () => {
    fetchMock.mockResolvedValueOnce(json({ a: 1 }));
    await answer(get('/api/planner'));
    await settle();
    fetchMock.mockResolvedValueOnce(json({ detail: 'locked' }, 500));
    const response = await answer(get('/api/planner'));
    await settle();
    expect(response.status).toBe(500);
    const kept = await storage.match(ORIGIN + '/api/planner', { cacheName: API });
    expect(await kept?.json()).toEqual({ a: 1 });
  });

  it.each(['/api/session', '/api/health', '/api/search?q=algo'])(
    '%s is never kept',
    async (path) => {
      fetchMock.mockResolvedValueOnce(json({ authenticated: true }));
      await answer(get(path));
      await settle();
      expect(storage.paths(API)).toEqual([]);
    },
  );

  it.each([
    '/api/settings',
    '/api/feed/rotate',
    '/api/notifications/test',
    '/api/chat/threads',
    '/api/chat/threads/7',
    '/api/courses/2030W-999.001/files',
    '/api/courses/2030W-999.001/%66iles',
    '/api/files/stop',
  ])('%s is never kept and never answered from a kept copy', async (path) => {
    fetchMock.mockResolvedValueOnce(json({ feed: { enabled: true, path: '/feed/secret.ics' } }));
    await answer(get(path));
    await settle();
    expect(storage.paths(API)).toEqual([]);
    // Even a copy that got there somehow is never answered.
    const cache = await storage.open(API);
    await cache.put(ORIGIN + path, json({ old: true }));
    fetchMock.mockRejectedValueOnce(new TypeError('Failed to fetch'));
    await expect(answer(get(path))).rejects.toThrow('Failed to fetch');
  });

  it.each([
    '/api/feed/rotate',
    '/api/feed/disable',
    '/api/notifications/test',
    '/api/courses/2030W-999.001/files',
    '/api/files/stop',
  ])('POST %s is sent on as it is and not kept', async (path) => {
    fetchMock.mockResolvedValueOnce(json({ path: '/feed/new.ics' }));
    const post = new Request(ORIGIN + path, { method: 'POST', body: '{}' });
    const response = await answer(post);
    await settle();
    expect(await response.json()).toEqual({ path: '/feed/new.ics' });
    expect(fetchMock).toHaveBeenCalledOnce();
    expect(storage.paths(API)).toEqual([]);
  });

  it.each([
    ['POST', '/api/chat/ask'],
    ['POST', '/api/%63hat/ask'],
    ['DELETE', '/api/chat/threads/7'],
  ])('%s %s is left to the browser, so that Stop closes the connection', (method, path) => {
    const request = new Request(ORIGIN + path, { method, body: method === 'POST' ? '{}' : null });
    expect(worker().handle(request, waitUntil)).toBeNull();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it('keeps at most so many, dropping the oldest', async () => {
    for (let i = 0; i <= MAX_SAVED_ANSWERS; i += 1) {
      fetchMock.mockResolvedValueOnce(json({ i }));
      await answer(get(`/api/week?start=${i}`));
      await settle();
    }
    const paths = storage.paths(API);
    expect(paths).toHaveLength(MAX_SAVED_ANSWERS);
    expect(paths).not.toContain('/api/week?start=0');
  });

  it('are sent on as they are when they change something; nothing is queued', async () => {
    fetchMock.mockRejectedValueOnce(new TypeError('Failed to fetch'));
    const post = new Request(ORIGIN + '/api/planner/items', { method: 'POST', body: '{}' });
    await expect(answer(post)).rejects.toThrow('Failed to fetch');
    await settle();
    expect(fetchMock).toHaveBeenCalledOnce();
    expect(storage.paths(API)).toEqual([]);
  });
});

describe('forgetting', () => {
  async function keepOne(): Promise<void> {
    fetchMock.mockResolvedValueOnce(json({ a: 1 }));
    await answer(get('/api/planner'));
    await settle();
    await storage.open(apiCacheName('older'));
    expect(storage.paths(API)).toEqual(['/api/planner']);
  }

  const apiCaches = async (): Promise<string[]> =>
    (await storage.keys()).filter((name) => name.startsWith('jkuhub-api-'));

  it('a 401 deletes every kept answer of every version', async () => {
    await keepOne();
    fetchMock.mockResolvedValueOnce(json({ detail: 'not authenticated' }, 401));
    const response = await answer(get('/api/today'));
    expect(response.status).toBe(401);
    expect(await apiCaches()).toEqual([]);
  });

  it('a 401 to a change deletes them too', async () => {
    await keepOne();
    fetchMock.mockResolvedValueOnce(json({ detail: 'not authenticated' }, 401));
    await answer(new Request(ORIGIN + '/api/timer/stop', { method: 'POST', body: '{}' }));
    expect(await apiCaches()).toEqual([]);
  });

  it('a logout deletes them, even when it fails', async () => {
    await keepOne();
    fetchMock.mockRejectedValueOnce(new TypeError('Failed to fetch'));
    const logout = new Request(ORIGIN + '/api/logout', { method: 'POST', body: '{}' });
    await expect(answer(logout)).rejects.toThrow();
    expect(await apiCaches()).toEqual([]);
    fetchMock.mockRejectedValueOnce(new TypeError('Failed to fetch'));
    await expect(answer(get('/api/planner'))).rejects.toThrow();
  });

  it('an answer that arrives after the logout is not kept', async () => {
    let finish: (response: Response) => void = () => {};
    fetchMock.mockReturnValueOnce(new Promise((resolve) => (finish = resolve)));
    const late = answer(get('/api/planner'));
    await Promise.resolve();
    await Promise.resolve();
    fetchMock.mockResolvedValueOnce(new Response(null, { status: 204 }));
    await answer(new Request(ORIGIN + '/api/logout', { method: 'POST', body: '{}' }));
    finish(json({ secret: true }));
    await late;
    await settle();
    expect(await storage.match(ORIGIN + '/api/planner', { cacheName: API })).toBeUndefined();
  });

  it('opening the login page deletes them', async () => {
    await keepOne();
    fetchMock.mockResolvedValueOnce(new Response('<html>', { status: 200 }));
    await answer(navigation('/login?next=%2F'));
    expect(await apiCaches()).toEqual([]);
  });
});

describe('the app shell', () => {
  const page = `<script>{version: ${JSON.stringify(VERSION)}}</script>`;

  function serve(overrides: Record<string, Response> = {}): void {
    fetchMock.mockImplementation((request) => {
      const path = new URL(request.url).pathname;
      if (overrides[path]) return Promise.resolve(overrides[path]);
      if (path === '/')
        return Promise.resolve(new Response(page, { headers: { 'Content-Type': 'text/html' } }));
      return Promise.resolve(new Response('x', { headers: { 'Content-Type': 'text/javascript' } }));
    });
  }

  it('is kept on install, page and files', async () => {
    serve();
    await worker().install();
    expect(storage.paths(SHELL).sort()).toEqual([
      '/',
      '/_app/immutable/assets/0.def.css',
      '/_app/immutable/entry/app.abc.js',
      '/favicon.svg',
      '/manifest.webmanifest',
    ]);
    expect(fetchMock.mock.calls.every(([request]) => request.cache === 'reload')).toBe(true);
  });

  it('is not kept when a file is answered with the page (a newer build replaced it)', async () => {
    serve({
      '/_app/immutable/entry/app.abc.js': new Response('<!doctype html>', {
        headers: { 'Content-Type': 'text/html' },
      }),
    });
    await expect(worker().install()).rejects.toThrow();
    expect(await storage.keys()).not.toContain(SHELL);
  });

  it('is not kept when the page belongs to another version', async () => {
    serve({ '/': new Response('<script>{version: "1"}</script>') });
    await expect(worker().install()).rejects.toThrow();
    expect(await storage.keys()).not.toContain(SHELL);
  });

  it('starts the app offline, but online the page always comes from the network', async () => {
    serve();
    await worker().install();
    fetchMock.mockReset();
    fetchMock.mockResolvedValueOnce(new Response('fresh'));
    expect(await (await answer(navigation('/planner'))).text()).toBe('fresh');
    fetchMock.mockRejectedValueOnce(new TypeError('Failed to fetch'));
    expect(await (await answer(navigation('/planner'))).text()).toBe(page);
  });

  it('serves built files from any kept version first', async () => {
    serve();
    await worker().install();
    fetchMock.mockReset();
    const response = await answer(get('/_app/immutable/entry/app.abc.js'));
    expect(await response.text()).toBe('x');
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it('activating deletes what the new version does not need', async () => {
    for (const name of [shellCacheName('1'), apiCacheName('1'), shellCacheName('2'), SHELL]) {
      await storage.open(name);
    }
    await worker().activate();
    expect(await storage.keys()).toEqual([shellCacheName('2'), SHELL]);
  });

  it('leaves the calendar feed to the browser, also offline and when opened as a page', async () => {
    serve();
    await worker().install();
    const w = worker();
    expect(w.handle(get('/feed/secret.ics'), waitUntil)).toBeNull();
    expect(w.handle(navigation('/feed/secret.ics'), waitUntil)).toBeNull();
    expect(w.handle(navigation('/feed'), waitUntil)).toBeNull();
  });

  it('leaves other origins, the version file and unknown paths alone', () => {
    const w = worker();
    expect(w.handle(new Request('https://example.org/x.js'), waitUntil)).toBeNull();
    expect(w.handle(get('/_app/version.json'), waitUntil)).toBeNull();
    expect(w.handle(get('/something.txt'), waitUntil)).toBeNull();
    expect(w.handle(navigation('/api/today'), waitUntil)).toBeNull();
  });
});
