<script lang="ts">
  import { resolve } from '$app/paths';
  import { onMount } from 'svelte';
  import { api } from '#lib/api/client.ts';
  import type { MensaResponse } from '#lib/api/types.ts';
  import { compactMenu, menuAge } from '#lib/mensa.ts';
  import { clock } from '#lib/state/clock.svelte.ts';
  import { reloadWhenStale } from '#lib/state/reload.svelte.ts';
  import { Resource } from '#lib/state/resource.svelte.ts';
  import { dateKey, formatDay } from '#lib/time.ts';

  // Compact and optional: nothing at all is shown while loading, after a failure or without data.
  const resource = new Resource<MensaResponse>();
  const rows = $derived(resource.data ? compactMenu(resource.data.restaurants) : []);
  const asOf = $derived(resource.data?.as_of ?? null);
  const old = $derived(menuAge(asOf, clock.today) === 'older');

  function load(): void {
    void resource.load((signal) => api.mensa(signal));
  }

  reloadWhenStale(load, () => resource.loadedAt);
  onMount(() => {
    load();
    return () => resource.cancel();
  });
</script>

{#if rows.length > 0 && !resource.error}
  <section aria-labelledby="mensa-today">
    <div class="mb-1.5 flex items-baseline justify-between gap-3">
      <h2 id="mensa-today" class="font-semibold">Mensa</h2>
      <a class="link text-sm" href={resolve('/(app)/mensa')}>Full menus</a>
    </div>
    <div class="card">
      {#if old && asOf}
        <p class="border-b border-line px-4 py-1.5 text-sm text-warn">
          Read on {formatDay(dateKey(asOf), clock.today)}, may be out of date
        </p>
      {/if}
      <ul class="divide-y divide-line">
        {#each rows as row, i (i)}
          <li class="px-4 py-2">
            <p class="font-medium wrap-anywhere">{row.name}</p>
            <p class="text-sm wrap-anywhere text-soft">
              {#if row.closed !== null}
                Closed: {row.closed}
              {:else}
                {row.dishes.join(' · ')}{row.more > 0 ? ` · ${row.more} more` : ''}
              {/if}
            </p>
          </li>
        {/each}
      </ul>
    </div>
  </section>
{/if}
