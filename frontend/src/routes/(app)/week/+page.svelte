<script lang="ts">
  import { resolve } from '$app/paths';
  import { page } from '$app/state';
  import { untrack } from 'svelte';
  import { api } from '#lib/api/client.ts';
  import type { HubEvent, WeekResponse } from '#lib/api/types.ts';
  import ChangeItem from '#lib/components/ChangeItem.svelte';
  import ErrorNotice from '#lib/components/ErrorNotice.svelte';
  import EventDialog from '#lib/components/EventDialog.svelte';
  import EventRow from '#lib/components/EventRow.svelte';
  import Icon from '#lib/components/Icon.svelte';
  import Skeleton from '#lib/components/Skeleton.svelte';
  import WeekGrid from '#lib/components/WeekGrid.svelte';
  import { clock } from '#lib/state/clock.svelte.ts';
  import { reloadWhenStale } from '#lib/state/reload.svelte.ts';
  import { Resource } from '#lib/state/resource.svelte.ts';
  import {
    addDays,
    formatDay,
    formatTime,
    formatWeekSpan,
    isDateKey,
    isoWeek,
    mondayOf,
  } from '#lib/time.ts';

  const resource = new Resource<WeekResponse>();
  const data = $derived(resource.data);

  const requested = $derived(page.url.searchParams.get('start'));
  const badStart = $derived(requested !== null && !isDateKey(requested));
  const thisMonday = $derived(mondayOf(clock.today));
  const monday = $derived(isDateKey(requested) ? mondayOf(requested) : thisMonday);
  const isEmpty = $derived(data !== null && data.days.every((day) => day.events.length === 0));

  let selected = $state.raw<HubEvent | null>(null);

  function select(event: HubEvent): void {
    selected = event;
  }

  async function load(): Promise<void> {
    await resource.load((signal) => api.week(monday, signal));
  }

  $effect(() => {
    void monday;
    untrack(() => {
      // Never show one week's events under another week's dates.
      resource.reset();
      selected = null;
      void load();
    });
  });
  $effect(() => () => resource.cancel());
  reloadWhenStale(
    () => void load(),
    () => resource.loadedAt,
  );
</script>

<svelte:head><title>Week {isoWeek(monday)} · JKU Hub</title></svelte:head>

<header class="mb-6">
  <h1 class="large-title">
    Week {isoWeek(monday)}
    <span class="mt-1 block text-[0.9375rem] font-normal tracking-normal text-soft">
      {formatWeekSpan(monday)}
    </span>
  </h1>
  <nav class="week-nav segmented glass mt-3" aria-label="Choose week">
    <a href={resolve(`/(app)/week?start=${addDays(monday, -7)}`)}>
      <Icon name="left" /><span class="sr-only">Previous week</span>
    </a>
    <a href={resolve('/(app)/week')} aria-current={monday === thisMonday ? 'date' : undefined}>
      This week
    </a>
    <a href={resolve(`/(app)/week?start=${addDays(monday, 7)}`)}>
      <Icon name="right" /><span class="sr-only">Next week</span>
    </a>
  </nav>
</header>

{#if badStart}
  <p class="mb-4 text-sm text-soft">“{requested}” is not a date, so this week is shown.</p>
{/if}

{#if resource.error}
  <div class="mb-4">
    <ErrorNotice
      title={data ? 'Could not refresh.' : 'Could not load this week.'}
      message={resource.error}
      note={data && resource.loadedAt ? `Showing data from ${formatTime(resource.loadedAt)}.` : ''}
      onretry={load}
      busy={resource.pending}
    />
  </div>
{/if}

{#if data}
  <div class="space-y-6" aria-busy={resource.pending}>
    {#if isEmpty}
      <p class="text-soft">No events this week.</p>
    {/if}

    <div class="rise hidden md:block">
      <WeekGrid days={data.days} onselect={select} />
    </div>

    <div class="space-y-6 md:hidden">
      {#each data.days as day, i (day.date)}
        <section aria-labelledby="day-{day.date}">
          <h2
            id="day-{day.date}"
            class={['section-label mb-2', day.date === clock.today && 'text-accent']}
          >
            {formatDay(day.date, clock.today, 'long')}
            {#if day.date === clock.today}<span class="normal-case">Today</span>{/if}
          </h2>
          {#if day.events.length > 0}
            <ul class="card grouped rise" style:--i={Math.min(i, 4)}>
              {#each day.events as event (event.id)}<EventRow {event} />{/each}
            </ul>
          {:else}
            <p class="px-4 text-sm text-soft">No events</p>
          {/if}
        </section>
      {/each}
    </div>

    <section aria-labelledby="changes">
      <h2 id="changes" class="section-label mb-2">Changes to this week</h2>
      <div class="card rise overflow-hidden" style:--i={1}>
        {#if data.changes.length > 0}
          <ul class="divide-y divide-line">
            {#each data.changes as change (change.id)}<ChangeItem {change} />{/each}
          </ul>
        {:else}
          <p class="px-4 py-3 text-soft">No recent changes.</p>
        {/if}
      </div>
    </section>
  </div>
{:else if resource.pending || !resource.error}
  <div class="card min-h-96"><Skeleton lines={8} label="Loading week…" /></div>
{/if}

<EventDialog event={selected} onclose={() => (selected = null)} />

<style>
  .week-nav > a {
    min-width: 2.75rem;
    padding-inline: 0.75rem;
  }

  .week-nav > a:hover:not([aria-current]) {
    color: var(--c-ink);
    background: var(--c-sunken);
  }

  /* Fingers need 44px. */
  @media (pointer: coarse) {
    .week-nav > a {
      min-height: 2.75rem;
    }
  }

  @media (prefers-reduced-motion: no-preference) {
    .rise,
    .rise > :global(.card) {
      animation: rise 420ms cubic-bezier(0.2, 0.8, 0.2, 1) backwards;
      animation-delay: calc(var(--i, 0) * 50ms);
    }

    .rise:has(> :global(.card)) {
      animation: none;
    }

    @keyframes rise {
      from {
        opacity: 0;
        transform: translateY(10px);
      }
    }
  }
</style>
