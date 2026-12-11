// State the shell's controls share between the rail (wide screens) and the More sheet (narrow
// ones): the sources' status and logging out. Only one of the two is on screen at a time.
import { resolve } from '$app/paths';
import { api, errorMessage } from '#lib/api/client.ts';
import type { HealthSummary, Level } from '#lib/health.ts';
import { forgetSavedData } from '#lib/pwa.ts';
import { connectors } from '#lib/state/connectors.svelte.ts';
import { offline } from '#lib/state/offline.svelte.ts';
import { sentence } from '#lib/time.ts';

/** The icons it shows (all of them names in Icon.svelte). */
type StatusIcon = 'check' | 'dots' | 'alert' | 'offline' | 'sync';

const HEALTH_ICONS: Record<Level, StatusIcon> = {
  good: 'check',
  info: 'dots',
  warn: 'alert',
  bad: 'alert',
};

class Status {
  readonly summary = $derived<HealthSummary>(
    offline.active ? { level: 'warn', text: 'Offline' } : connectors.summary,
  );
  readonly spinning = $derived(connectors.anyRunning && !offline.active);
  readonly icon = $derived<StatusIcon>(
    offline.active ? 'offline' : connectors.anyRunning ? 'sync' : HEALTH_ICONS[this.summary.level],
  );
  /** Text colour for the summary: only a problem stands out. */
  readonly tone = $derived(
    this.summary.level === 'warn' ? 'text-warn' : this.summary.level === 'bad' ? 'text-bad' : '',
  );
}

export const status = new Status();

class Logout {
  error = $state<string | null>(null);
  busy = $state(false);

  async run(): Promise<void> {
    this.busy = true;
    this.error = null;
    // Before and after: whatever happens to the request, nothing kept stays behind.
    await forgetSavedData();
    try {
      await api.logout();
      await forgetSavedData();
      // A full page load drops everything that is still in memory.
      window.location.assign(resolve('/login'));
    } catch (error) {
      this.error = `You are still logged in. ${sentence(errorMessage(error))} The data kept for offline reading was deleted.`;
      this.busy = false;
    }
  }
}

export const logout = new Logout();
