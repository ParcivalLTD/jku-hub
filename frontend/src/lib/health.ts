import type { Connector, ConnectorHealth } from './api/types';

export const HEALTH_LABEL: Record<ConnectorHealth, string> = {
  ok: 'Working',
  degraded: 'Working with problems',
  auth_required: 'JKU login needed',
  broken: 'Not working',
  never_run: 'Not synced yet',
};

export const HEALTH_HELP: Record<ConnectorHealth, string> = {
  ok: 'The last sync succeeded.',
  degraded: 'The last sync worked only partly. Some data may be missing or old.',
  auth_required: 'The JKU session has expired. Data stays as it was until you log in again.',
  broken: 'The last syncs failed. Data may be old.',
  never_run: 'This source has not been synced yet.',
};

export function healthLabel(health: string): string {
  return (HEALTH_LABEL as Record<string, string>)[health] ?? 'Unknown state';
}

export function healthHelp(health: string): string {
  return (HEALTH_HELP as Record<string, string>)[health] ?? 'JKU Hub reported an unknown state.';
}

// Worst first.
const SEVERITY: readonly ConnectorHealth[] = [
  'auth_required',
  'broken',
  'degraded',
  'never_run',
  'ok',
];

export type Level = 'good' | 'info' | 'warn' | 'bad';

export interface HealthSummary {
  level: Level;
  text: string;
}

export function levelOf(health: string): Level {
  switch (health) {
    case 'ok':
      return 'good';
    case 'never_run':
      return 'info';
    case 'degraded':
      return 'warn';
    default:
      return 'bad';
  }
}

export function summarize(connectors: readonly Connector[]): HealthSummary {
  if (connectors.length === 0) return { level: 'info', text: 'No sources' };
  if (connectors.some((c) => c.running)) {
    const worst = worstHealth(connectors);
    return { level: levelOf(worst), text: 'Syncing…' };
  }
  const worst = worstHealth(connectors);
  const count = connectors.filter((c) => c.health === worst).length;
  const sources = count === 1 ? '1 source' : `${count} sources`;
  switch (worst) {
    case 'ok':
      return { level: 'good', text: 'All sources OK' };
    case 'never_run':
      return { level: 'info', text: `${sources} not synced yet` };
    case 'degraded':
      return { level: 'warn', text: `${sources} with problems` };
    case 'auth_required':
      return { level: 'bad', text: 'JKU login needed' };
    case 'broken':
      return { level: 'bad', text: `${sources} not working` };
  }
}

function worstHealth(connectors: readonly Connector[]): ConnectorHealth {
  return SEVERITY.find((health) => connectors.some((c) => c.health === health)) ?? 'broken';
}

export function needsLogin(connectors: readonly Connector[]): boolean {
  return connectors.some((c) => c.health === 'auth_required');
}

/** Names of the connectors that finished a run between two polls. */
export function finishedSince(before: readonly Connector[], after: readonly Connector[]): string[] {
  const previous = new Map(before.map((c) => [c.name, c]));
  return after
    .filter((c) => {
      const old = previous.get(c.name);
      if (!old || c.running) return false;
      return old.running || old.last_success_at !== c.last_success_at;
    })
    .map((c) => c.name);
}

/** True when a manual JKU login failed after `before` (the previous error time). */
export function failedLoginSince(connector: Connector, before: string | null | undefined): boolean {
  return (
    (connector.last_error ?? '').startsWith('manual login failed') &&
    connector.last_error_at !== (before ?? null)
  );
}
