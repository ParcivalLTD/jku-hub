import { dev } from '$app/env';
import { updated } from '$app/state';

/**
 * Registers the service worker where the browser allows one (localhost or HTTPS). Elsewhere, such
 * as plain HTTP from another device, the app works the same, only without offline reading.
 */
export function startServiceWorker(): () => void {
  if (dev || typeof navigator === 'undefined' || !('serviceWorker' in navigator)) return () => {};
  const container = navigator.serviceWorker;
  // A new version took over: let SvelteKit compare versions, which offers a reload.
  const onChange = (): void => void updated.check();
  container.addEventListener('controllerchange', onChange);
  container
    .register('/service-worker.js', { type: 'module', scope: '/', updateViaCache: 'none' })
    .catch((error: unknown) => console.warn('Offline reading is not available:', error));
  return () => container.removeEventListener('controllerchange', onChange);
}
