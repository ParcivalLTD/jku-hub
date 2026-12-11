<script lang="ts">
  import { resolve } from '$app/paths';
  import { onMount, untrack } from 'svelte';
  import { api, errorMessage, isSilent } from '#lib/api/client.ts';
  import ChangeItem from '#lib/components/ChangeItem.svelte';
  import CourseLink from '#lib/components/CourseLink.svelte';
  import DeadlineRow from '#lib/components/DeadlineRow.svelte';
  import ErrorNotice from '#lib/components/ErrorNotice.svelte';
  import EventRow from '#lib/components/EventRow.svelte';
  import ExternalLink from '#lib/components/ExternalLink.svelte';
  import Icon from '#lib/components/Icon.svelte';
  import MensaCard from '#lib/components/MensaCard.svelte';
  import NextClass from '#lib/components/NextClass.svelte';
  import PatchErrors from '#lib/components/PatchErrors.svelte';
  import Skeleton from '#lib/components/Skeleton.svelte';
  import { moduleLabel, replaceDeadline } from '#lib/deadlines.ts';
  import { clock } from '#lib/state/clock.svelte.ts';
  import { DeadlineActions } from '#lib/state/deadline-actions.svelte.ts';
  import { offline } from '#lib/state/offline.svelte.ts';
  import { reloadWhenStale } from '#lib/state/reload.svelte.ts';
  import { today, todayNews } from '#lib/state/today.svelte.ts';
  import { dateKey, formatDateTime, formatDay, formatTime, isoWeek, toMs } from '#lib/time.ts';

  const VISIT_DELAY_MS = 5000;

  // Shared with the home page's glance cards: one GET /api/today per visit to either.
  const resource = today.resource;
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
    const answer = await today.load();
    if (!answer) return;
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
  });
</script>

<svelte:head><title>Today · JKU Hub</title></svelte:head>

{#snippet eyebrow(id: string, icon: 'calendar' | 'clock' | 'bell', text: string)}
  <h2
    {id}
    class="inline-flex items-center gap-1.5 text-xs font-semibold tracking-[0.04em] text-accent uppercase"
  >
    <Icon name={icon} />{text}
  </h2>
{/snippet}

<header class="mb-6">
  <h1 class="large-title">Today</h1>
  <p class="mt-1 text-[0.9375rem] text-soft">
    {formatDay(clock.today, undefined, 'long')} · Week {isoWeek(clock.today)}
  </p>
</header>

{#if resource.error}
  <div class="mb-4">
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
  <div class="mb-4">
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
  <!-- Widgets: one column on a phone, a 12-column grid on a wide screen. -->
  <div class="widgets grid grid-cols-1 gap-4 lg:grid-cols-12">
    <div class="widget-slot rise lg:col-span-7" style:--i={0}>
      <NextClass today={data.today} nextEvent={data.next_event} />
    </div>

    <section class="widget card rise lg:col-span-5" style:--i={1} aria-labelledby="due">
      <div class="flex min-h-6 items-center justify-between gap-3">
        {@render eyebrow('due', 'clock', 'Due in the next 72 hours')}
        <a class="link text-sm whitespace-nowrap" href={resolve('/(app)/deadlines')}>
          All deadlines
        </a>
      </div>
      {#if deadlines.length > 0}
        <ul class="grouped widget-list">
          {#each deadlines as deadline (deadline.id)}
            <DeadlineRow {deadline} {actions} />
          {/each}
        </ul>
      {:else}
        <p class="mt-2 text-soft">Nothing due in the next 72 hours.</p>
      {/if}
    </section>

    <section class="widget card rise lg:col-span-7" style:--i={2} aria-labelledby="schedule">
      {@render eyebrow('schedule', 'calendar', 'Schedule')}
      {#if data.today.length > 0}
        <ul class="grouped widget-list">
          {#each data.today as event (event.id)}<EventRow {event} />{/each}
        </ul>
      {:else}
        <p class="mt-2 text-soft">Nothing scheduled today.</p>
      {/if}
    </section>

    <div class="widget-slot rise flex flex-col gap-4 lg:col-span-5" style:--i={3}>
      <MensaCard />

      {#if news}
        <section class="widget card" aria-labelledby="news">
          {@render eyebrow('news', 'bell', 'New since your last visit')}
          {#if news.since}
            <p class="mt-1 text-sm text-soft">
              Last visit: {formatDateTime(news.since, clock.today)}
            </p>
          {/if}
          {#if news.news.changes.length + news.news.deadlines.length > 0}
            <ul class="widget-list divide-y divide-line">
              {#each news.news.deadlines as deadline (deadline.id)}
                <li class="space-y-0.5 px-5 py-2.5">
                  <p class="text-xs font-semibold text-accent">New deadline</p>
                  <p class="font-medium wrap-anywhere">
                    <ExternalLink url={deadline.url} hint="opens Moodle in a new tab">
                      {deadline.title}
                    </ExternalLink>
                  </p>
                  <p class="text-sm wrap-anywhere text-soft">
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
            <p class="mt-2 text-soft">Nothing new.</p>
          {:else}
            <p class="mt-2 text-soft">
              This is your first visit. Changes from now on will be listed here.
            </p>
          {/if}
        </section>
      {/if}
    </div>
  </div>
{:else if resource.pending || !resource.error}
  <div class="widgets grid grid-cols-1 gap-4 lg:grid-cols-12">
    <div class="card rounded-[24px] lg:col-span-7">
      <Skeleton lines={5} label="Loading Today…" />
    </div>
    <div class="card rounded-[24px] lg:col-span-5">
      <Skeleton lines={4} label="Loading deadlines…" />
    </div>
  </div>
{/if}

<PatchErrors {actions} {deadlines} />

<style>
  /* A widget: a glass card with more room and rounder corners than a list card. */
  .widget,
  .widget-slot > :global(.card) {
    border-radius: 24px;
    overflow: hidden;
  }

  .widget {
    padding: 1.125rem 1.25rem;
  }

  .widget-slot:not(.flex) > :global(.card) {
    height: 100%;
  }

  /* Lists run to the widget's edges, as in an inset grouped list. */
  .widget-list {
    margin: 0.375rem -1.25rem -1.125rem;
  }

  .widget-list > :global(li) {
    padding-inline: 1.25rem;
  }

  .widget-list > :global(li + li::before) {
    left: calc(var(--row-inset, 1rem) + 0.25rem);
  }

  @media (prefers-reduced-motion: no-preference) {
    /* On the glass itself, not on a wrapper: a fading wrapper would cut the glass off from what
       it blurs. "backwards", so that the hover lift is not overridden once it has run. */
    .rise:not(.widget-slot),
    .widget-slot.rise > :global(*) {
      animation: rise 420ms cubic-bezier(0.2, 0.8, 0.2, 1) backwards;
      animation-delay: calc(var(--i, 0) * 50ms);
    }

    @keyframes rise {
      from {
        opacity: 0;
        transform: translateY(10px);
      }
    }
  }

  /* A slight lift under the pointer. */
  @media (hover: hover) and (pointer: fine) and (prefers-reduced-motion: no-preference) {
    .widget,
    .widget-slot > :global(.card) {
      transition:
        transform 220ms cubic-bezier(0.2, 0.8, 0.2, 1),
        box-shadow 220ms ease,
        --sheen 200ms ease,
        background-color 180ms ease;
    }

    .widget:hover,
    .widget-slot > :global(.card:hover) {
      transform: translateY(-2px);
      box-shadow:
        var(--c-glass-shadow),
        0 16px 40px rgb(31 38 70 / 12%);
    }
  }
</style>
