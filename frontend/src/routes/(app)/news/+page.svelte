<script lang="ts">
  import { onMount, tick } from 'svelte';
  import { api, errorMessage, isSilent } from '#lib/api/client.ts';
  import type { NewsResponse } from '#lib/api/types.ts';
  import ChangeItem from '#lib/components/ChangeItem.svelte';
  import ErrorNotice from '#lib/components/ErrorNotice.svelte';
  import Skeleton from '#lib/components/Skeleton.svelte';
  import {
    appendPage,
    countSince,
    groupByDay,
    refreshFeed,
    startFeed,
    visitLine,
    type Feed,
  } from '#lib/newsFeed.ts';
  import { clock } from '#lib/state/clock.svelte.ts';
  import { reloadWhenStale } from '#lib/state/reload.svelte.ts';
  import { Resource } from '#lib/state/resource.svelte.ts';
  import { todayNews } from '#lib/state/today.svelte.ts';
  import { formatDateTime, formatDay, formatRelativeDay, formatTime } from '#lib/time.ts';

  /** The first page; `feed` is everything loaded so far. */
  const resource = new Resource<NewsResponse>();
  let feed = $state.raw<Feed | null>(null);

  let loadingMore = $state(false);
  let moreError = $state<string | null>(null);
  let announcement = $state('');
  let moreController: AbortController | null = null;

  const days = $derived(groupByDay(feed?.changes ?? []));
  const fresh = $derived(feed ? countSince(feed.changes, feed.since) : 0);
  /** The newest change that was there at the last visit; the line is drawn above it. */
  const firstSeen = $derived(feed && fresh > 0 ? (feed.changes[fresh]?.id ?? null) : null);

  async function load(): Promise<void> {
    const page = await resource.load((signal) => api.news(null, signal));
    if (!page) return;
    feed = feed
      ? refreshFeed(feed, page)
      : startFeed(page, visitLine(todayNews.view, page.last_visit_at, Date.now()));
  }

  async function loadMore(): Promise<void> {
    const before = feed?.nextBefore ?? null;
    if (before === null || loadingMore) return;
    const controller = new AbortController();
    moreController = controller;
    loadingMore = true;
    moreError = null;
    try {
      const page = await api.news(before, controller.signal);
      if (!feed) return;
      const known = feed.changes.length;
      const shownBefore = new Set(feed.changes.map((change) => change.id));
      feed = appendPage(feed, page);
      announcement = `${feed.changes.length - known} older items loaded.`;
      // The button may be gone now, and the reader should go on at the first new item.
      const first = feed.changes.find((change) => !shownBefore.has(change.id));
      await tick();
      const element = first ? document.getElementById(`change-${first.id}`) : null;
      if (element) {
        element.tabIndex = -1;
        element.focus({ preventScroll: true });
      }
    } catch (error) {
      if (!isSilent(error)) moreError = errorMessage(error);
    } finally {
      loadingMore = false;
    }
  }

  reloadWhenStale(
    () => void load(),
    () => resource.loadedAt,
  );
  onMount(() => {
    void load();
    return () => {
      resource.cancel();
      moreController?.abort();
    };
  });
</script>

<svelte:head><title>News · JKU Hub</title></svelte:head>

{#snippet line(since: string)}
  <p class="flex items-center gap-3 py-1 text-sm font-semibold text-accent">
    <span class="h-0.5 flex-1 bg-accent" aria-hidden="true"></span>
    <span class="text-center">
      ↑ New since your last visit, {formatDateTime(since, clock.today)}
    </span>
    <span class="h-0.5 flex-1 bg-accent" aria-hidden="true"></span>
  </p>
{/snippet}

<div class="mx-auto max-w-3xl">
  <div class="mb-6">
    <h1 class="large-title">News</h1>
    {#if feed?.since}
      <p class="text-[0.9375rem] text-soft">
        {#if fresh > 0}
          {fresh}{firstSeen === null && feed.nextBefore !== null ? ' or more' : ''} new since your last
          visit
        {:else}
          Nothing new since your last visit, {formatDateTime(feed.since, clock.today)}
        {/if}
      </p>
    {/if}
  </div>

  {#if resource.error}
    <div class="mb-3">
      <ErrorNotice
        title={feed ? 'Could not refresh.' : 'Could not load the news.'}
        message={resource.error}
        note={feed && resource.loadedAt
          ? `Showing data from ${formatTime(resource.loadedAt)}.`
          : ''}
        onretry={load}
        busy={resource.pending}
      />
    </div>
  {/if}

  {#if feed}
    {#if feed.changes.length > 0}
      <div class="space-y-6" aria-busy={resource.pending || loadingMore}>
        {#each days as { day, changes } (day)}
          {@const index = changes.findIndex((change) => change.id === firstSeen)}
          {#if index === 0 && feed.since}{@render line(feed.since)}{/if}
          <section aria-labelledby="day-{day}" class="rise">
            <h2 id="day-{day}" class="section-label mb-2">
              {formatRelativeDay(day, clock.today)}
              {#if day && formatRelativeDay(day, clock.today) !== formatDay(day, clock.today)}
                <span class="font-normal tracking-normal normal-case">
                  {formatDay(day, clock.today)}
                </span>
              {/if}
            </h2>
            <ul class="card grouped">
              {#each changes as change, i (change.id)}
                {#if index > 0 && i === index && feed.since}
                  <li class="since px-4">{@render line(feed.since)}</li>
                {/if}
                <ChangeItem {change} news class="grouped-row" />
              {/each}
            </ul>
          </section>
        {/each}

        {#if feed.nextBefore === null && firstSeen === null && fresh > 0 && feed.since}
          {@render line(feed.since)}
        {/if}

        {#if moreError}
          <ErrorNotice
            title="Could not load older news."
            message={moreError}
            onretry={loadMore}
            busy={loadingMore}
          />
        {/if}
        {#if feed.nextBefore === null}
          <p class="text-center text-sm text-faint">That is everything JKU Hub has noticed.</p>
        {:else if !moreError}
          <p class="text-center">
            <button type="button" class="btn" onclick={loadMore} disabled={loadingMore}>
              {loadingMore ? 'Loading…' : 'Load older news'}
            </button>
          </p>
        {/if}
      </div>
    {:else}
      <div class="card px-5 py-4 text-soft">
        <p>No news yet. Changes that JKU Hub notices from now on are listed here.</p>
      </div>
    {/if}
  {:else if resource.pending || !resource.error}
    <div class="card"><Skeleton lines={8} label="Loading news…" /></div>
  {/if}

  <p role="status" class="sr-only">{announcement}</p>
</div>

<style>
  .since {
    border-block: 1px solid var(--c-line);
  }

  @media (prefers-reduced-motion: no-preference) {
    .rise {
      animation: rise 420ms cubic-bezier(0.2, 0.8, 0.2, 1) both;
    }
  }

  @keyframes rise {
    from {
      opacity: 0;
      transform: translateY(8px);
    }
  }
</style>
