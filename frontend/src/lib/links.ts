/** Only http(s) links from the API become links; "javascript:" and the like do not. */
export function externalUrl(url: string | null | undefined): string | null {
  if (!url) return null;
  try {
    const parsed = new URL(url);
    return parsed.protocol === 'https:' || parsed.protocol === 'http:' ? parsed.href : null;
  } catch {
    return null;
  }
}

/** The official page for exam registrations. JKU Hub itself never registers for anything. */
export const KUSSS_EXAMS_URL = 'https://www.kusss.jku.at/kusss/szsearchexam.action';

/** A course key as a URL segment, or null when it cannot be one (then nothing is linked). */
export function courseParam(key: string | null | undefined): string | null {
  if (!key || /^\.+$/.test(key) || /[/\\\s]/.test(key)) return null;
  try {
    return encodeURIComponent(key);
  } catch {
    return null; // Half a surrogate pair.
  }
}

/** Where to go after the login: a path inside this app, nothing else. */
export function safeNext(next: string | null): string {
  if (!next || !next.startsWith('/') || next.startsWith('//')) return '/';
  if (/[\\\s]/.test(next) || next.startsWith('/login')) return '/';
  return next;
}
