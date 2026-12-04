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
    class="btn btn-quiet px-1.5 font-semibold text-accent sm:px-2.5"
    title="Study timer running: {title}"
  >
    <Icon name="clock" />
    <span class="sr-only">Study timer running, {title}:</span>
    <span class="tabular-nums">{formatClock(elapsedMs(running.started_at, clock.now))}</span>
  </a>
{/if}
