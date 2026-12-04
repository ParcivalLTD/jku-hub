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

<div class="mb-3 flex flex-wrap items-center gap-x-4 gap-y-2">
  <h1 class="text-xl font-semibold">
    Week {isoWeek(monday)}
    <span class="ml-1 text-base font-normal whitespace-nowrap text-soft">
      {formatWeekSpan(monday)}
    </span>
  </h1>
  <nav class="flex gap-1.5 sm:ml-auto" aria-label="Choose week">
    <a class="btn px-2" href={resolve(`/(app)/week?start=${addDays(monday, -7)}`)}>
      <Icon name="left" /><span class="sr-only">Previous week</span>
    </a>
    <a
      class="btn"
      href={resolve('/(app)/week')}
      aria-current={monday === thisMonday ? 'date' : undefined}
    >
      This week
    </a>
    <a class="btn px-2" href={resolve(`/(app)/week?start=${addDays(monday, 7)}`)}>
      <Icon name="right" /><span class="sr-only">Next week</span>
    </a>
  </nav>
</div>

{#if badStart}
  <p class="mb-3 text-sm text-soft">“{requested}” is not a date, so this week is shown.</p>
{/if}

{#if resource.error}
  <div class="mb-3">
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
  <div aria-busy={resource.pending}>
    {#if isEmpty}
      <p class="mb-3 text-soft">No events this week.</p>
    {/if}

    <div class="hidden md:block">
      <WeekGrid days={data.days} onselect={select} />
    </div>

    <div class="space-y-4 md:hidden">
      {#each data.days as day (day.date)}
        <section aria-labelledby="day-{day.date}">
          <h2
            id="day-{day.date}"
            class={['mb-1 font-semibold', day.date === clock.today && 'text-accent']}
          >
            {formatDay(day.date, clock.today, 'long')}
            {#if day.date === clock.today}<span class="text-sm">Today</span>{/if}
          </h2>
          {#if day.events.length > 0}
            <ul class="card divide-y divide-line overflow-hidden">
              {#each day.events as event (event.id)}<EventRow {event} />{/each}
            </ul>
          {:else}
            <p class="text-sm text-faint">No events</p>
          {/if}
        </section>
      {/each}
    </div>

    <section class="mt-5" aria-labelledby="changes">
      <h2 id="changes" class="mb-1.5 font-semibold">Changes to this week</h2>
      <div class="card">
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
