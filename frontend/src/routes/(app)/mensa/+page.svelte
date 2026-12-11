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

<div class="mb-6">
  <h1 class="large-title">Mensa</h1>
  {#if data}
    <p class="text-[0.9375rem] text-soft">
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
    <div class="gap-5 md:columns-2 xl:columns-3">
      {#each data.restaurants as restaurant, r (r)}
        {@const state = restaurantState(restaurant)}
        <section
          class="card widget mb-5 break-inside-avoid"
          style:--i={Math.min(r, 5)}
          aria-labelledby="restaurant-{r}"
        >
          <h2 id="restaurant-{r}" class="eyebrow wrap-anywhere">
            <Icon name="pin" />{restaurant.name}
          </h2>
          {#if state === 'closed'}
            <p class="flex gap-2">
              <span class="pt-0.5 text-warn"><Icon name="ban" /></span>
              <span class="wrap-anywhere">
                <strong class="font-semibold">Closed:</strong>
                {restaurant.closed_reason}
              </span>
            </p>
          {:else if state === 'none'}
            <p class="text-soft">No menu published.</p>
          {:else}
            <div class="space-y-3 divide-y divide-line [&>*+*]:pt-3">
              {#each filledGroups(restaurant) as group, g (g)}
                <div>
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
                              <span
                                class="ml-1 rounded-lg bg-accent-wash px-2 py-0.5 text-xs font-semibold text-accent"
                              >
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

<style>
  .widget {
    border-radius: 24px;
    padding: 1.125rem 1.25rem;
    transition:
      --sheen 200ms ease,
      background-color 180ms ease,
      box-shadow 180ms ease,
      transform 220ms ease;
  }

  .eyebrow {
    display: flex;
    align-items: center;
    gap: 0.35rem;
    margin-bottom: 0.625rem;
    font-size: 0.75rem;
    font-weight: 600;
    letter-spacing: 0.04em;
    text-transform: uppercase;
    color: var(--c-accent);
  }

  @media (prefers-reduced-motion: no-preference) {
    .widget {
      animation: rise 420ms cubic-bezier(0.2, 0.8, 0.2, 1) both;
      animation-delay: calc(var(--i, 0) * 40ms);
    }

    @media (hover: hover) {
      .widget:hover {
        transform: translateY(-2px);
      }
    }
  }

  @keyframes rise {
    from {
      opacity: 0;
      transform: translateY(8px);
    }
  }
</style>
