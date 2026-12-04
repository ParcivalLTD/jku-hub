import { untrack } from 'svelte';
import { MINUTE } from '../time';
import { connectors } from './connectors.svelte';

/**
 * Reloads a page's data when a sync has finished, and when the user comes back to a tab whose
 * data is more than a minute old. Call during component initialisation.
 */
export function reloadWhenStale(load: () => void, loadedAt: () => number | null): void {
  let seen = untrack(() => connectors.dataVersion);

  $effect(() => {
    if (connectors.dataVersion === seen) return;
    seen = connectors.dataVersion;
    untrack(load);
  });

  $effect(() => {
    const onVisible = (): void => {
      const at = loadedAt();
      if (document.visibilityState === 'visible' && at !== null && Date.now() - at > MINUTE) {
        load();
      }
    };
    document.addEventListener('visibilitychange', onVisible);
    return () => document.removeEventListener('visibilitychange', onVisible);
  });
}
