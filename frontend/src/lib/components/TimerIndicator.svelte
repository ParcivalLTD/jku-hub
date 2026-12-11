<script lang="ts">
  import { resolve } from '$app/paths';
  import { clock } from '#lib/state/clock.svelte.ts';
  import { studyTimer } from '#lib/state/timer.svelte.ts';
  import { elapsedMs, formatClock, sessionTitle } from '#lib/timer.ts';
  import Icon from './Icon.svelte';

  const running = $derived(studyTimer.running);
</script>

{#if running}
  {@const title = sessionTitle(running)}
  <a
    href={resolve('/(app)/timer')}
    class="glass inline-flex h-11 items-center gap-1.5 rounded-full px-3.5 text-sm font-semibold text-accent focus-visible:rounded-full"
    title="Study timer running: {title}"
  >
    <Icon name="stopwatch" size="1.15rem" />
    <span class="sr-only">Study timer running, {title}:</span>
    <span class="tabular-nums">{formatClock(elapsedMs(running.started_at, clock.now))}</span>
  </a>
{/if}
