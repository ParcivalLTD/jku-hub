<script lang="ts">
  import { resolve } from '$app/paths';
  import { onMount } from 'svelte';
  import { api } from '#lib/api/client.ts';
  import type { MensaResponse } from '#lib/api/types.ts';
  import { compactMenu, menuAge } from '#lib/mensa.ts';
  import { clock } from '#lib/state/clock.svelte.ts';
  import { reloadWhenStale } from '#lib/state/reload.svelte.ts';
  import { Resource } from '#lib/state/resource.svelte.ts';
  import Icon from './Icon.svelte';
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
  <section aria-labelledby="mensa-today" class="card overflow-hidden px-5 pt-[1.125rem]">
    <div class="flex min-h-6 items-center justify-between gap-3">
      <h2
        id="mensa-today"
        class="inline-flex items-center gap-1.5 text-xs font-semibold tracking-[0.04em] text-accent uppercase"
      >
        <Icon name="sun" />Mensa
      </h2>
      <a class="link text-sm" href={resolve('/(app)/mensa')}>Full menus</a>
    </div>
    <div class="-mx-5 mt-1.5">
      {#if old && asOf}
        <p class="mx-4 mt-1 rounded-lg bg-warn-wash px-3 py-1.5 text-sm text-warn">
          Read on {formatDay(dateKey(asOf), clock.today)}, may be out of date
        </p>
      {/if}
      <ul class="grouped pb-1.5">
        {#each rows as row, i (i)}
          <li class="grouped-row block px-5 [--row-inset:1.25rem]">
            <p class="text-base font-medium wrap-anywhere">{row.name}</p>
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
