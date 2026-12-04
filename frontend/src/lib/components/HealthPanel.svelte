<script lang="ts">
  import { healthHelp, healthLabel, levelOf, type Level } from '#lib/health.ts';
  import { clock } from '#lib/state/clock.svelte.ts';
  import { connectors } from '#lib/state/connectors.svelte.ts';
  import { formatAgo, formatDateTime, formatTime, sentence } from '#lib/time.ts';
  import Dialog from './Dialog.svelte';
  import ErrorNotice from './ErrorNotice.svelte';
  import Icon, { type IconName } from './Icon.svelte';
  import Skeleton from './Skeleton.svelte';

  interface Props {
    open: boolean;
    onclose: () => void;
  }
  let { open, onclose }: Props = $props();

  const ICONS: Record<Level, IconName> = {
    good: 'check',
    info: 'dots',
    warn: 'alert',
    bad: 'alert',
  };
  const COLORS: Record<Level, string> = {
    good: 'text-accent',
    info: 'text-faint',
    warn: 'text-warn',
    bad: 'text-bad',
  };
  const resource = connectors.resource;
  const busy = $derived(connectors.syncing !== null);
</script>

{#snippet footer()}
  <button
    type="button"
    class="btn btn-primary"
    disabled={busy || connectors.anyRunning || connectors.list.length === 0}
    onclick={() => connectors.sync()}
  >
    <Icon name="sync" spin={busy || connectors.anyRunning} />
    {connectors.anyRunning ? 'Syncing…' : 'Sync now'}
  </button>
  {#if connectors.needsLogin}
    <button
      type="button"
      class="btn"
      disabled={connectors.loggingIn}
      onclick={() => connectors.relogin()}
    >
      <Icon name="key" />
      {connectors.loggingIn ? 'Logging in…' : 'Log in to JKU again'}
    </button>
  {/if}
{/snippet}

<Dialog {open} title="Sources" placement="side" {onclose} {footer}>
  <div class="space-y-3">
    {#if resource.error}
      <ErrorNotice
        title="Could not load the source status."
        message={resource.error}
        note={resource.data && resource.loadedAt
          ? `Showing the status from ${formatTime(resource.loadedAt)}.`
          : ''}
        onretry={() => void connectors.refresh()}
        busy={resource.pending}
      />
    {/if}
    {#if connectors.actionError}
      <ErrorNotice title="" message={connectors.actionError} />
    {/if}
    <div role="status">
      {#if connectors.notice}
        <p class="rounded-lg bg-accent-wash px-3 py-2 text-sm">{connectors.notice}</p>
      {/if}
    </div>

    {#if resource.data}
      <ul class="divide-y divide-line">
        {#each connectors.list as connector (connector.name)}
          {@const level = levelOf(connector.health)}
          <li class="grid grid-cols-[minmax(0,1fr)_auto] gap-x-3 py-2.5 first:pt-0 last:pb-0">
            <div class="min-w-0 space-y-0.5">
              <p class="font-medium wrap-anywhere">{connector.label}</p>
              <p class={['flex items-center gap-1.5 text-sm font-semibold', COLORS[level]]}>
                <Icon name={ICONS[level]} />{healthLabel(connector.health)}
                {#if connector.running}
                  <span class="inline-flex items-center gap-1 font-normal text-soft">
                    <Icon name="sync" spin /> Syncing now
                  </span>
                {/if}
              </p>
              {#if connector.health !== 'ok'}
                <p class="text-sm text-soft">{healthHelp(connector.health)}</p>
              {/if}
              {#if connector.last_error}
                <p class="text-sm wrap-anywhere text-soft">
                  <span class="text-faint">
                    Last error{connector.last_error_at
                      ? `, ${formatDateTime(connector.last_error_at, clock.today)}`
                      : ''}:
                  </span>
                  {sentence(connector.last_error)}
                </p>
              {/if}
              <p class="text-sm text-faint">
                {#if connector.last_success_at}
                  Last success: {formatDateTime(connector.last_success_at, clock.today)}
                  ({formatAgo(connector.last_success_at, clock.minute)})
                {:else}
                  Last success: never
                {/if}
                {#if connector.next_run_at}
                  · Next: {formatDateTime(connector.next_run_at, clock.today)}
                {/if}
              </p>
            </div>
            <button
              type="button"
              class="btn self-start"
              disabled={busy || connector.running}
              onclick={() => connectors.sync(connector.name)}
            >
              Sync<span class="sr-only"> {connector.label}</span>
            </button>
          </li>
        {:else}
          <li class="text-soft">No sources are configured.</li>
        {/each}
      </ul>
    {:else if !resource.error}
      <Skeleton lines={4} label="Loading source status…" />
    {/if}
  </div>
</Dialog>
