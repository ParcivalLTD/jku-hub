import { isApiCache } from './offline';

/**
 * Deletes every API answer kept for offline reading. Without a secure context (plain HTTP from
 * another device) there is no Cache Storage, and nothing was kept.
 */
export async function forgetSavedData(): Promise<void> {
  if (typeof caches === 'undefined') return;
  try {
    for (const name of await caches.keys()) {
      if (isApiCache(name)) await caches.delete(name);
    }
  } catch {
    // Storage blocked: then nothing could be kept either.
  }
}
