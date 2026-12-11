// The settings page: how settings are shown and explained. Everything here is
// read-only except the calendar feed (create a new link, turn off) and the test message; the rest
// is set in JKU Hub's configuration.

import type { NotificationSettings } from './api/types';

/** Where the feed's link may lead: one segment below /feed/, nothing that changes the URL. */
const FEED_PATH = /^\/feed\/[A-Za-z0-9._~%-]+$/;

/**
 * The calendar feed's full link: this page's origin and the path from the API. null when there
 * is no path, or when the path would lead anywhere but a feed on this very origin.
 */
export function feedLink(origin: string, path: string | null | undefined): string | null {
  if (!path || !FEED_PATH.test(path) || path.includes('..')) return null;
  try {
    const url = new URL(path, `${origin}/`);
    if (url.origin !== origin || url.pathname !== path || url.search || url.hash) return null;
    return url.href;
  } catch {
    return null;
  }
}

/** Only this computer can reach such a host; a phone or another device cannot. */
export function isLoopback(hostname: string): boolean {
  const host = hostname.toLowerCase().replace(/^\[|\]$/g, '');
  return (
    host === 'localhost' ||
    host.endsWith('.localhost') ||
    host === '::1' ||
    /^127(?:\.\d{1,3}){3}$/.test(host)
  );
}

export interface NtfyTarget {
  host: string;
  /** Empty when the target names no topic. */
  topic: string;
}

/**
 * Host and topic of the ntfy target, and nothing else: no scheme, no user name or token, no query.
 * The API sends "host/topic" already; this also holds should it ever send a full URL.
 */
export function ntfyTarget(target: string | null | undefined): NtfyTarget | null {
  let rest = (target ?? '').trim();
  if (!rest) return null;
  rest = rest.replace(/^[a-z][a-z0-9+.-]*:\/\//i, '');
  rest = rest.split(/[?#]/, 1)[0] ?? '';
  const slash = rest.indexOf('/');
  let host = slash === -1 ? rest : rest.slice(0, slash);
  const path = slash === -1 ? '' : rest.slice(slash + 1);
  // "user:token@host": the part before the last @ is never shown.
  host = host.slice(host.lastIndexOf('@') + 1);
  if (!host) return null;
  const topic = path.split('/').find((part) => part !== '') ?? '';
  return { host, topic };
}

export type SettingLevel = 'off' | 'good' | 'warn' | 'bad';

export interface SettingState {
  level: SettingLevel;
  text: string;
}

export function notificationState(n: NotificationSettings): SettingState {
  if (!n.configured) return { level: 'off', text: 'Off' };
  if (n.refused) return { level: 'bad', text: 'Refused, nothing is sent' };
  if (n.last_error) return { level: 'warn', text: 'On, the last message failed' };
  return { level: 'good', text: 'On' };
}

/** What the test message did, for 409 (not configured) and 502 (ntfy refused or unreachable). */
export function testFailure(status: number | null): string {
  if (status === 409) return 'Not sent: notifications are not configured.';
  if (status === 502) return 'Not sent: the ntfy server refused it or cannot be reached.';
  return 'Not sent.';
}
