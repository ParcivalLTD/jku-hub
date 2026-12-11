// The service worker's logic, kept apart from src/service-worker so that it can be tested.
//
// - The app shell (index.html and every built file) is kept per version, for starting offline.
// - GET /api answers are fetched from the network first; only when the network fails is the kept
//   copy answered, marked with SAVED_AT_HEADER so that the page can say how old it is.
// - Nothing else is ever answered from a cache, and nothing is ever queued or sent later.
// - Chat requests other than GET (asking, deleting a thread) are left to the browser.
// - Settings, calendar feed, notification, chat and Moodle file download answers are never kept
//   (see offline.ts), and the feed itself (/feed/*) is left to the browser entirely.
// - All kept API answers are deleted on logout, on any 401, and when the login page opens.

import {
  apiCacheName,
  cachesToDelete,
  isApiCache,
  isApiPath,
  isFeedPath,
  isSavedApi,
  MAX_SAVED_ANSWERS,
  SAVED_AT_HEADER,
  shellCacheName,
} from './offline';

export interface WorkerDeps {
  caches: CacheStorage;
  fetch: (request: Request) => Promise<Response>;
  /** The app version, as in index.html. */
  version: string;
  /** The site's origin, e.g. "http://127.0.0.1:8321". */
  origin: string;
  /** Built files with a hash in their name: they never change. */
  immutable: readonly string[];
  /** The files of static/. */
  assets: readonly string[];
  now: () => number;
}

export type WaitUntil = (promise: Promise<unknown>) => void;

/** Where the app's single page is. Every other path of the app is the same page. */
const SHELL = '/';

function isHtml(response: Response): boolean {
  return (response.headers.get('Content-Type') ?? '').toLowerCase().includes('text/html');
}

function isJson(response: Response): boolean {
  return (response.headers.get('Content-Type') ?? '').toLowerCase().includes('application/json');
}

/**
 * The chat's part of the API, as the backend routes it: it decodes %-escapes first, so
 * "/api/%63hat/ask" is the chat too.
 */
export function isChatPath(pathname: string): boolean {
  let path: string;
  try {
    path = decodeURIComponent(pathname);
  } catch {
    return false;
  }
  return path === '/api/chat' || path.startsWith('/api/chat/');
}

export function createWorker(deps: WorkerDeps) {
  const { caches, version, origin } = deps;
  const shellName = shellCacheName(version);
  const apiName = apiCacheName(version);
  const pathOf = (file: string): string => new URL(file, `${origin}/`).pathname;
  const assetPaths = new Set(deps.assets.map(pathOf));

  /** Deletes every kept API answer, of every version. */
  async function forget(): Promise<void> {
    for (const name of await caches.keys()) {
      if (isApiCache(name)) await caches.delete(name);
    }
  }

  async function install(): Promise<void> {
    const files = [...new Set([...deps.immutable, ...deps.assets].map(pathOf))].filter(
      (path) => path !== '/service-worker.js',
    );
    const cache = await caches.open(shellName);
    try {
      await Promise.all([
        ...files.map(async (path) => {
          const response = await deps.fetch(new Request(origin + path, { cache: 'reload' }));
          // The server answers a missing file with index.html; that must never be kept as a file.
          if (!response.ok || (isHtml(response) && !path.endsWith('.html'))) {
            throw new Error(`Cannot keep ${path} (${response.status})`);
          }
          await cache.put(origin + path, response);
        }),
        (async () => {
          const response = await deps.fetch(new Request(origin + SHELL, { cache: 'reload' }));
          const text = response.ok ? await response.text() : '';
          // A page of another version would load files that are not kept.
          if (!text.includes(JSON.stringify(version))) {
            throw new Error(`The page at ${SHELL} is not version ${version}`);
          }
          await cache.put(
            origin + SHELL,
            new Response(text, { headers: { 'Content-Type': 'text/html; charset=utf-8' } }),
          );
        })(),
      ]);
    } catch (error) {
      await caches.delete(shellName);
      throw error;
    }
  }

  async function activate(): Promise<void> {
    for (const name of cachesToDelete(await caches.keys(), version)) await caches.delete(name);
  }

  async function keep(cache: Cache, request: Request, response: Response): Promise<void> {
    const body = await response.text();
    await cache.put(
      request,
      new Response(body, {
        headers: {
          'Content-Type': response.headers.get('Content-Type') ?? 'application/json',
          [SAVED_AT_HEADER]: new Date(deps.now()).toISOString(),
        },
      }),
    );
    const keys = await cache.keys();
    for (const old of keys.slice(0, Math.max(0, keys.length - MAX_SAVED_ANSWERS))) {
      await cache.delete(old);
    }
  }

  /** Any API request: a 401 means the session is gone, and with it everything kept. */
  async function passApi(request: Request): Promise<Response> {
    const response = await deps.fetch(request);
    if (response.status === 401) await forget();
    return response;
  }

  async function logout(request: Request): Promise<Response> {
    await forget();
    try {
      return await deps.fetch(request);
    } finally {
      // Again, in case an answer was kept while the logout was on its way.
      await forget();
    }
  }

  async function networkFirst(request: Request, waitUntil: WaitUntil): Promise<Response> {
    // Opened before the request is sent: if the API caches are deleted meanwhile (logout, 401),
    // the answer goes into the deleted cache and is never seen again.
    const cache = await caches.open(apiName);
    let response: Response;
    try {
      response = await deps.fetch(request);
    } catch (error) {
      // Looked up by name now, so a deleted cache is never read.
      const kept = await caches.match(request, { cacheName: apiName, ignoreVary: true });
      if (kept) return kept;
      throw error;
    }
    if (response.status === 401) {
      await forget();
    } else if (response.status === 200 && isJson(response)) {
      waitUntil(keep(cache, request, response.clone()).catch(() => {}));
    }
    return response;
  }

  async function navigate(request: Request, url: URL): Promise<Response> {
    if (url.pathname === '/login' || url.pathname.startsWith('/login/')) await forget();
    try {
      return await deps.fetch(request);
    } catch (error) {
      const shell = await caches.match(origin + SHELL, { cacheName: shellName });
      if (shell) return shell;
      throw error;
    }
  }

  async function immutableFile(request: Request): Promise<Response> {
    // Any version's copy: a page of the previous version may still be open.
    const kept = await caches.match(request);
    return kept ?? deps.fetch(request);
  }

  async function staticFile(request: Request): Promise<Response> {
    try {
      return await deps.fetch(request);
    } catch (error) {
      const kept = await caches.match(request, { cacheName: shellName });
      if (kept) return kept;
      throw error;
    }
  }

  /** The answer to a request, or null when the browser should handle it as usual. */
  function handle(request: Request, waitUntil: WaitUntil): Promise<Response> | null {
    const url = new URL(request.url);
    if (url.origin !== origin) return null;
    // The calendar feed: never kept, and never answered with the app instead.
    if (isFeedPath(url.pathname)) return null;
    if (isApiPath(url.pathname)) {
      if (request.mode === 'navigate') return null;
      // Asking streams the answer for minutes; the browser does it directly, so that Stop closes
      // the real connection. Nothing in the chat is ever kept anyway.
      if (request.method !== 'GET' && isChatPath(url.pathname)) return null;
      if (request.method === 'POST' && url.pathname === '/api/logout') return logout(request);
      if (isSavedApi(request.method, url, origin)) return networkFirst(request, waitUntil);
      return passApi(request);
    }
    if (request.method !== 'GET') return null;
    if (request.mode === 'navigate') return navigate(request, url);
    if (url.pathname.startsWith('/_app/immutable/')) return immutableFile(request);
    if (assetPaths.has(url.pathname)) return staticFile(request);
    return null;
  }

  return { install, activate, handle, forget };
}
