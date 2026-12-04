import { api, ApiError, errorMessage, isSilent } from '../api/client';
import type { Connector } from '../api/types';
import {
  failedLoginSince,
  finishedSince,
  needsLogin,
  summarize,
  type HealthSummary,
} from '../health';
import { MINUTE, sentence } from '../time';
import { offline } from './offline.svelte';
import { Resource } from './resource.svelte';

const IDLE_POLL_MS = MINUTE;
const BUSY_POLL_MS = 2000;
/** After a sync or login request, poll quickly for at least this long. */
const SYNC_WATCH_MS = 15_000;
const LOGIN_WATCH_MS = 5 * MINUTE;

const LOGIN_NOTICE =
  'A browser window opens on the machine running JKU Hub. Log in to JKU there; this page notices by itself.';

class Connectors {
  readonly resource = new Resource<Connector[]>();
  readonly list = $derived(this.resource.data ?? []);
  readonly summary = $derived.by<HealthSummary>(() => {
    if (this.resource.data) {
      return this.resource.error
        ? { level: 'warn', text: 'Status may be old' }
        : summarize(this.resource.data);
    }
    return this.resource.error
      ? { level: 'bad', text: 'Status unknown' }
      : { level: 'info', text: 'Checking…' };
  });
  readonly needsLogin = $derived(needsLogin(this.list));
  readonly anyRunning = $derived(this.list.some((c) => c.running));

  /** Grows whenever a sync finished, so pages know when to reload their data. */
  dataVersion = $state(0);

  /** Which request is being sent: "*" for all, or a connector name. */
  syncing = $state<string | null>(null);
  loggingIn = $state(false);
  notice = $state<string | null>(null);
  actionError = $state<string | null>(null);

  #timer: ReturnType<typeof setTimeout> | null = null;
  #watchUntil = 0;
  #waitingForLogin = false;
  #errorsBefore = new Map<string, string | null>();
  #active = false;

  start(): () => void {
    this.#active = true;
    const onVisible = (): void => {
      if (document.visibilityState === 'visible') void this.refresh();
    };
    document.addEventListener('visibilitychange', onVisible);
    void this.refresh();
    return () => {
      this.#active = false;
      document.removeEventListener('visibilitychange', onVisible);
      this.#clearTimer();
      this.resource.cancel();
    };
  }

  async refresh(): Promise<void> {
    this.#clearTimer();
    const before = this.resource.data;
    const after = await this.resource.load((signal) => api.connectors(signal));
    if (before && after && finishedSince(before, after).length > 0) this.dataVersion += 1;
    if (after) this.#checkProgress(after);
    this.#schedule();
  }

  async sync(connector?: string): Promise<void> {
    this.syncing = connector ?? '*';
    this.actionError = null;
    this.notice = null;
    try {
      const { started } = await api.sync(connector);
      this.notice =
        started.length > 0
          ? `Sync started: ${started.map((name) => this.labelOf(name)).join(', ')}.`
          : 'Nothing was started. A sync may already be running.';
      this.#watch(SYNC_WATCH_MS);
      await this.refresh();
    } catch (error) {
      if (!isSilent(error)) {
        this.actionError = `Sync did not start. ${sentence(errorMessage(error))}`;
      }
    } finally {
      this.syncing = null;
    }
  }

  async relogin(): Promise<void> {
    this.loggingIn = true;
    this.actionError = null;
    this.notice = null;
    try {
      await api.relogin();
      this.notice = LOGIN_NOTICE;
      this.#waitForLogin();
      await this.refresh();
    } catch (error) {
      if (error instanceof ApiError && error.status === 409) {
        // Already open: keep watching for it.
        this.#waitForLogin();
        await this.refresh();
      }
      if (!isSilent(error)) {
        this.actionError = `The JKU login was not opened. ${sentence(errorMessage(error))}`;
      }
    } finally {
      this.loggingIn = false;
    }
  }

  labelOf(name: string): string {
    return this.list.find((c) => c.name === name)?.label ?? name;
  }

  clearMessages(): void {
    this.actionError = null;
    if (!this.#waitingForLogin) this.notice = null;
  }

  #watch(ms: number): void {
    this.#watchUntil = Math.max(this.#watchUntil, Date.now() + ms);
  }

  #waitForLogin(): void {
    this.#waitingForLogin = true;
    this.#errorsBefore = new Map(this.list.map((c) => [c.name, c.last_error_at]));
    this.#watch(LOGIN_WATCH_MS);
  }

  #checkProgress(connectors: readonly Connector[]): void {
    if (!this.#waitingForLogin) return;
    if (!needsLogin(connectors)) {
      this.#waitingForLogin = false;
      this.#watchUntil = 0;
      this.actionError = null;
      this.notice = 'Logged in to JKU again.';
      this.dataVersion += 1;
    } else if (connectors.some((c) => failedLoginSince(c, this.#errorsBefore.get(c.name)))) {
      const failed = connectors.find((c) => failedLoginSince(c, this.#errorsBefore.get(c.name)));
      this.#waitingForLogin = false;
      this.#watchUntil = 0;
      this.notice = null;
      this.actionError = sentence(failed?.last_error ?? 'The manual login failed');
    } else if (Date.now() > this.#watchUntil) {
      this.#waitingForLogin = false;
      this.notice = null;
      this.actionError = 'JKU Hub has not seen a successful JKU login yet.';
    }
  }

  #schedule(): void {
    if (!this.#active || document.visibilityState === 'hidden') return;
    this.#clearTimer();
    // The offline copy may say "running" for ever.
    const busy = !offline.active && (this.anyRunning || Date.now() < this.#watchUntil);
    this.#timer = setTimeout(() => void this.refresh(), busy ? BUSY_POLL_MS : IDLE_POLL_MS);
  }

  #clearTimer(): void {
    if (this.#timer) clearTimeout(this.#timer);
    this.#timer = null;
  }
}

export const connectors = new Connectors();
