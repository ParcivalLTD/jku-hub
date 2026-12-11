// Shared by the service worker and the page: which answers are kept for offline reading, where,
// and how a kept answer is recognised. Nothing here may use the DOM.

/** Set by the service worker on an answer that comes from its cache: when it was kept (ISO). */
export const SAVED_AT_HEADER = 'X-JKU-Hub-Saved-At';

/** API answers, one cache per app version. Deleted on logout, on a 401 and on the login page. */
export const API_CACHE_PREFIX = 'jkuhub-api-';
/** The app itself, one cache per app version. */
export const SHELL_CACHE_PREFIX = 'jkuhub-shell-';

/** At most this many answers are kept; the oldest go first. */
export const MAX_SAVED_ANSWERS = 200;

/**
 * Never kept: the session (it must always be asked anew), the health check, and search answers,
 * which are for one query each and would push the useful answers out.
 */
const NEVER_SAVED = new Set(['/api/session', '/api/health', '/api/search', '/api/login']);

/**
 * Never kept either, with everything below them: the settings hold the calendar feed's secret
 * link, the feed and notification answers are secrets or one-off results, and chat answers are
 * private conversations that must never outlive the session. The answers
 * about Moodle file downloads describe a job that is running now, and folders on this computer.
 */
const NEVER_SAVED_TREES = [
  '/api/settings',
  '/api/feed',
  '/api/notifications',
  '/api/chat',
  '/api/files',
];

/** A course's downloaded files and download job (`/api/courses/{key}/files`), never kept. */
const COURSE_FILES = /^\/api\/courses\/.*\/files(?:\/|$)/;

/**
 * The calendar feed itself (`/feed/<secret>.ics`). It belongs to calendar apps, not to this app:
 * the service worker never touches it, not even offline.
 */
export function isFeedPath(pathname: string): boolean {
  return pathname === '/feed' || pathname.startsWith('/feed/');
}

export function isApiPath(pathname: string): boolean {
  return pathname === '/api' || pathname.startsWith('/api/');
}

const inTree = (pathname: string, root: string): boolean =>
  pathname === root || pathname.startsWith(`${root}/`);

/**
 * The path as the backend routes it: it decodes %-escapes first, so "/api/%73ettings" is the
 * settings. null when it cannot be decoded.
 */
function routedPath(pathname: string): string | null {
  try {
    return decodeURIComponent(pathname);
  } catch {
    return null;
  }
}

/** May the answer to this request be kept for offline reading? */
export function isSavedApi(method: string, url: URL, origin: string): boolean {
  if (method !== 'GET' || url.origin !== origin || !isApiPath(url.pathname)) return false;
  const path = routedPath(url.pathname);
  return (
    path !== null &&
    isApiPath(path) &&
    !NEVER_SAVED.has(path) &&
    !NEVER_SAVED_TREES.some((root) => inTree(path, root)) &&
    !COURSE_FILES.test(path)
  );
}

export function isApiCache(name: string): boolean {
  return name.startsWith(API_CACHE_PREFIX);
}

export const apiCacheName = (version: string): string => API_CACHE_PREFIX + version;
export const shellCacheName = (version: string): string => SHELL_CACHE_PREFIX + version;

/**
 * Caches a new version no longer needs: other versions' API answers (their shape may differ), and
 * every older app version except the newest one, which pages still open on it may need.
 * `names` is in creation order, as `caches.keys()` gives it.
 */
export function cachesToDelete(names: readonly string[], version: string): string[] {
  const shell = shellCacheName(version);
  const api = apiCacheName(version);
  const olderShells = names.filter((name) => name.startsWith(SHELL_CACHE_PREFIX) && name !== shell);
  const keep = new Set([shell, api, olderShells.at(-1)]);
  return names.filter(
    (name) => (name.startsWith(SHELL_CACHE_PREFIX) || isApiCache(name)) && !keep.has(name),
  );
}

/**
 * When the data on screen was fetched: the oldest of the given moments (milliseconds), or null.
 */
export function oldestOf(times: Iterable<number>): number | null {
  let oldest: number | null = null;
  for (const time of times) {
    if (Number.isFinite(time) && (oldest === null || time < oldest)) oldest = time;
  }
  return oldest;
}
