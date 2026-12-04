<script lang="ts">
  import type { Change } from '#lib/api/types.ts';
  import { oldAndNew } from '#lib/events.ts';
  import { clock } from '#lib/state/clock.svelte.ts';
  import Icon from './Icon.svelte';

  interface Props {
    change: Change;
  }
  let { change }: Props = $props();
  const rows = $derived(oldAndNew(change, clock.minute));
</script>

{#each rows as row (row.what)}
  <p class="text-sm text-soft">
    <span class="text-faint">{row.what}:</span>
    {#if row.from !== null}
      <span class="sr-only">was</span>
      <del class="wrap-anywhere">{row.from}</del>
    {/if}
    {#if row.from !== null && row.to !== null}
      <Icon name="arrow" size="0.9em" />
    {/if}
    {#if row.to !== null}
      <span class="sr-only">now</span>
      <ins class="font-medium wrap-anywhere text-ink">{row.to}</ins>
    {/if}
  </p>
{/each}
