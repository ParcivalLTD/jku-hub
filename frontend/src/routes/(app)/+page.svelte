<script lang="ts">
  import { resolve } from '$app/paths';
  import { onMount, untrack } from 'svelte';
  import { api, errorMessage, isSilent, savedAt } from '#lib/api/client.ts';
  import type { TodayResponse } from '#lib/api/types.ts';
  import ChangeItem from '#lib/components/ChangeItem.svelte';
  import CourseLink from '#lib/components/CourseLink.svelte';
  import DeadlineRow from '#lib/components/DeadlineRow.svelte';
  import ErrorNotice from '#lib/components/ErrorNotice.svelte';
  import EventRow from '#lib/components/EventRow.svelte';
  import ExternalLink from '#lib/components/ExternalLink.svelte';
  import MensaCard from '#lib/components/MensaCard.svelte';
  import NextClass from '#lib/components/NextClass.svelte';
  import PatchErrors from '#lib/components/PatchErrors.svelte';
  import Skeleton from '#lib/components/Skeleton.svelte';
  import WeeklyPlanCard from '#lib/components/WeeklyPlanCard.svelte';
  import { moduleLabel, replaceDeadline } from '#lib/deadlines.ts';
  import { clock } from '#lib/state/clock.svelte.ts';
  import { DeadlineActions } from '#lib/state/deadline-actions.svelte.ts';
  import { offline } from '#lib/state/offline.svelte.ts';
  import { reloadWhenStale } from '#lib/state/reload.svelte.ts';
  import { Resource } from '#lib/state/resource.svelte.ts';
  import { todayNews } from '#lib/state/today.svelte.ts';
  import { dateKey, formatDateTime, formatDay, formatTime, isoWeek, toMs } from '#lib/time.ts';

  const VISIT_DELAY_MS = 5000;

  const resource = new Resource<TodayResponse>();
  const data = $derived(resource.data);
  const loaded = $derived(data !== null);

  const actions = new DeadlineActions((saved) => {
    if (!resource.data) return;
    resource.data = {
      ...resource.data,
      deadlines_72h: replaceDeadline(resource.data.deadlines_72h, saved),
    };
  });
  const deadlines = $derived(actions.overlay(data?.deadlines_72h ?? []));
  const news = $derived(todayNews.view);

  async function load(): Promise<void> {
    const answer = await resource.load((signal) => api.today(signal));
    if (!answer) return;
    // The offline copy's "now" is long past.
    if (savedAt(answer) === null) clock.sync(answer.now);
    todayNews.update(answer);
    actions.settle();
  }

  // -- keep up with the time --------------------------------------------------------------
  // Once a minute: the next class has begun, or a new day has.
  $effect(() => {
    const minute = clock.minute;
    untrack(() => {
      if (!data || resource.pending) return;
      const started = data.next_event !== null && toMs(data.next_event.start) <= minute;
      if (started || dateKey(data.now) !== clock.today) void load();
    });
  });

  // -- remember the visit -----------------------------------------------------------------
  let visitError = $state<string | null>(null);
  let visiting = $state(false);

  async function recordVisit(): Promise<void> {
    visiting = true;
    try {
      await api.visit();
      visitError = null;
    } catch (error) {
      if (!isSilent(error)) visitError = errorMessage(error);
    } finally {
      visiting = false;
    }
  }

  $effect(() => {
    // Offline, the page shows old data, which is not a visit; nothing is sent later either.
    if (!loaded || offline.active) return;
    const whenVisible = (): void => {
      if (document.visibilityState === 'hidden') return;
      document.removeEventListener('visibilitychange', whenVisible);
      void recordVisit();
    };
    const timer = setTimeout(() => {
      // Opened in a background tab: not seen yet.
      document.addEventListener('visibilitychange', whenVisible);
      whenVisible();
    }, VISIT_DELAY_MS);
    return () => {
      clearTimeout(timer);
      document.removeEventListener('visibilitychange', whenVisible);
    };
  });

  reloadWhenStale(
    () => void load(),
    () => resource.loadedAt,
  );
  onMount(() => {
    void load();
    return () => resource.cancel();
  });
</script>

<svelte:head><title>Today · JKU Hub</title></svelte:head>

<div class="mb-3 flex flex-wrap items-baseline gap-x-3">
  <h1 class="text-xl font-semibold">Today</h1>
  <p class="text-soft">
    {formatDay(clock.today, undefined, 'long')} · Week {isoWeek(clock.today)}
  </p>
</div>

{#if resource.error}
  <div class="mb-3">
    <ErrorNotice
      title={data ? 'Could not refresh.' : 'Could not load Today.'}
      message={resource.error}
      note={data && resource.loadedAt ? `Showing data from ${formatTime(resource.loadedAt)}.` : ''}
      onretry={load}
      busy={resource.pending}
    />
  </div>
{/if}

{#if visitError}
  <div class="mb-3">
    <ErrorNotice
      title="This visit was not recorded."
      message={visitError}
      note="Until it is, the same news will show up as new again."
      onretry={recordVisit}
      busy={visiting}
    />
  </div>
{/if}

{#if data}
  <div class="grid items-start gap-4 lg:grid-cols-[minmax(0,1.55fr)_minmax(0,1fr)]">
    <div class="space-y-4">
      <NextClass today={data.today} nextEvent={data.next_event} />

      <section aria-labelledby="schedule">
        <h2 id="schedule" class="mb-1.5 font-semibold">Schedule</h2>
        <div class="card overflow-hidden">
          {#if data.today.length > 0}
            <ul class="divide-y divide-line">
              {#each data.today as event (event.id)}<EventRow {event} />{/each}
            </ul>
          {:else}
            <p class="px-4 py-3 text-soft">Nothing scheduled today.</p>
          {/if}
        </div>
      </section>

      <WeeklyPlanCard />
    </div>

    <div class="space-y-4">
      <section aria-labelledby="due">
        <div class="mb-1.5 flex items-baseline justify-between gap-3">
          <h2 id="due" class="font-semibold">Due in the next 72 hours</h2>
          <a class="link text-sm" href={resolve('/(app)/deadlines')}>All deadlines</a>
        </div>
        <div class="card">
          {#if deadlines.length > 0}
            <ul class="divide-y divide-line">
              {#each deadlines as deadline (deadline.id)}
                <DeadlineRow {deadline} {actions} />
              {/each}
            </ul>
          {:else}
            <p class="px-4 py-3 text-soft">Nothing due in the next 72 hours.</p>
          {/if}
        </div>
      </section>

      <MensaCard />

      {#if news}
        <section aria-labelledby="news">
          <h2 id="news" class="mb-1.5 font-semibold">New since your last visit</h2>
          <div class="card">
            {#if news.since}
              <p class="border-b border-line px-4 py-2 text-sm text-faint">
                Last visit: {formatDateTime(news.since, clock.today)}
              </p>
            {/if}
            {#if news.news.changes.length + news.news.deadlines.length > 0}
              <ul class="divide-y divide-line">
                {#each news.news.deadlines as deadline (deadline.id)}
                  <li class="space-y-0.5 px-4 py-2.5">
                    <p class="text-xs font-semibold text-accent">New deadline</p>
                    <p class="font-medium wrap-anywhere">
                      <ExternalLink url={deadline.url} hint="opens Moodle in a new tab">
                        {deadline.title}
                      </ExternalLink>
                    </p>
                    <p class="text-sm wrap-anywhere text-faint">
                      {moduleLabel(deadline.module)}
                      {#if deadline.course_name}
                        · <CourseLink courseKey={deadline.course_key}>
                          {deadline.course_name}
                        </CourseLink>
                      {/if}
                    </p>
                    <p class="text-sm text-soft">
                      Due {formatDateTime(deadline.due, clock.today)}
                    </p>
                  </li>
                {/each}
                {#each news.news.changes as change (change.id)}<ChangeItem {change} />{/each}
              </ul>
            {:else if news.since}
              <p class="px-4 py-3 text-soft">Nothing new.</p>
            {:else}
              <p class="px-4 py-3 text-soft">
                This is your first visit. Changes from now on will be listed here.
              </p>
            {/if}
          </div>
        </section>
      {/if}
    </div>
  </div>
{:else if resource.pending || !resource.error}
  <div class="grid gap-4 lg:grid-cols-[minmax(0,1.55fr)_minmax(0,1fr)]">
    <div class="card"><Skeleton lines={5} label="Loading Today…" /></div>
    <div class="card"><Skeleton lines={4} label="Loading deadlines…" /></div>
  </div>
{/if}

<PatchErrors {actions} {deadlines} />
