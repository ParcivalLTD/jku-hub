<script lang="ts">
  import { onMount } from 'svelte';
  import { api } from '#lib/api/client.ts';
  import type { MensaResponse } from '#lib/api/types.ts';
  import ErrorNotice from '#lib/components/ErrorNotice.svelte';
  import Icon from '#lib/components/Icon.svelte';
  import Skeleton from '#lib/components/Skeleton.svelte';
  import { allergenText, filledGroups, menuAge, priceText, restaurantState } from '#lib/mensa.ts';
  import { clock } from '#lib/state/clock.svelte.ts';
  import { reloadWhenStale } from '#lib/state/reload.svelte.ts';
  import { Resource } from '#lib/state/resource.svelte.ts';
  import { dateKey, formatDateTime, formatDay, formatTime } from '#lib/time.ts';

  const resource = new Resource<MensaResponse>();
  const data = $derived(resource.data);
  const age = $derived(data ? menuAge(data.as_of, clock.today) : 'unknown');

  async function load(): Promise<void> {
    await resource.load((signal) => api.mensa(signal));
  }

  reloadWhenStale(
    () => void load(),
    () => resource.loadedAt,
  );
  onMount(() => {
    void load();
    return () => resource.cancel();
  });
</script>

<svelte:head><title>Mensa · JKU Hub</title></svelte:head>

<div class="mb-3 flex flex-wrap items-baseline justify-between gap-x-3">
  <h1 class="text-xl font-semibold">Mensa</h1>
  {#if data}
    <p class="text-sm text-faint">
      {data.as_of ? `As of ${formatDateTime(data.as_of, clock.today)}` : 'Not read yet'}
    </p>
  {/if}
</div>

{#if resource.error}
  <div class="mb-3">
    <ErrorNotice
      title={data ? 'Could not refresh.' : 'Could not load the menus.'}
      message={resource.error}
      note={data && resource.loadedAt ? `Showing data from ${formatTime(resource.loadedAt)}.` : ''}
      onretry={load}
      busy={resource.pending}
    />
  </div>
{/if}

{#if data}
  {#if age === 'older' && data.as_of}
    <p
      class="mb-3 flex items-center gap-2 rounded-lg border border-line bg-warn-wash px-3 py-2 text-sm"
    >
      <span class="text-warn"><Icon name="alert" size="1.1rem" /></span>
      These menus were read on {formatDay(dateKey(data.as_of), clock.today)} and may be out of date.
    </p>
  {/if}

  {#if data.restaurants.length > 0}
    <!-- Columns, so that a short card does not leave a gap under it. -->
    <div class="gap-4 md:columns-2 xl:columns-3">
      {#each data.restaurants as restaurant, r (r)}
        {@const state = restaurantState(restaurant)}
        <section class="card mb-4 break-inside-avoid" aria-labelledby="restaurant-{r}">
          <h2
            id="restaurant-{r}"
            class="border-b border-line px-4 py-2.5 font-semibold wrap-anywhere"
          >
            {restaurant.name}
          </h2>
          {#if state === 'closed'}
            <p class="flex gap-2 px-4 py-3">
              <span class="pt-0.5 text-warn"><Icon name="ban" /></span>
              <span class="wrap-anywhere">
                <strong class="font-semibold">Closed:</strong>
                {restaurant.closed_reason}
              </span>
            </p>
          {:else if state === 'none'}
            <p class="px-4 py-3 text-soft">No menu published.</p>
          {:else}
            <div class="divide-y divide-line">
              {#each filledGroups(restaurant) as group, g (g)}
                <div class="px-4 py-2.5">
                  {#if group.name.trim()}
                    <h3 class="mb-1 text-sm font-semibold text-soft wrap-anywhere">{group.name}</h3>
                  {/if}
                  <ul class="space-y-2">
                    {#each group.dishes as dish, d (d)}
                      {@const prices = priceText(dish.prices)}
                      {@const allergens = allergenText(dish)}
                      <li>
                        <div class="flex flex-wrap items-baseline gap-x-3">
                          <p class="min-w-0 flex-1 basis-40 font-medium wrap-anywhere">
                            {dish.name}
                            {#if dish.category}
                              <span class="ml-1 text-xs font-semibold text-accent">
                                {dish.category}
                              </span>
                            {/if}
                          </p>
                          {#if prices}
                            <p class="text-sm text-soft tabular-nums wrap-anywhere">
                              <span class="sr-only">Price:</span>
                              {prices}
                            </p>
                          {/if}
                        </div>
                        {#if dish.sides}
                          <p class="text-sm wrap-anywhere text-soft">{dish.sides}</p>
                        {/if}
                        {#if allergens}
                          <p class="text-xs wrap-anywhere text-faint">{allergens}</p>
                        {/if}
                      </li>
                    {/each}
                  </ul>
                </div>
              {/each}
            </div>
          {/if}
        </section>
      {/each}
    </div>
  {:else}
    <div class="card px-4 py-4 text-soft">
      <p>
        {data.as_of
          ? 'No menu published.'
          : 'No menus yet. They appear here after the first successful sync.'}
      </p>
    </div>
  {/if}
{:else if resource.pending || !resource.error}
  <div class="card"><Skeleton lines={8} label="Loading the menus…" /></div>
{/if}
