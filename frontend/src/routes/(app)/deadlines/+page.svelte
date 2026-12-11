<script lang="ts">
  import { untrack } from 'svelte';
  import { api } from '#lib/api/client.ts';
  import type { Deadline } from '#lib/api/types.ts';
  import DeadlineRow from '#lib/components/DeadlineRow.svelte';
  import ErrorNotice from '#lib/components/ErrorNotice.svelte';
  import PatchErrors from '#lib/components/PatchErrors.svelte';
  import Skeleton from '#lib/components/Skeleton.svelte';
  import {
    courseOptions,
    filterDeadlines,
    groupByUrgency,
    moduleLabel,
    moduleOptions,
    NO_FILTER,
    replaceDeadline,
  } from '#lib/deadlines.ts';
  import { clock } from '#lib/state/clock.svelte.ts';
  import { DeadlineActions } from '#lib/state/deadline-actions.svelte.ts';
  import { reloadWhenStale } from '#lib/state/reload.svelte.ts';
  import { Resource } from '#lib/state/resource.svelte.ts';
  import { formatTime } from '#lib/time.ts';

  const resource = new Resource<Deadline[]>();
  const actions = new DeadlineActions((saved) => {
    if (resource.data) resource.data = replaceDeadline(resource.data, saved);
  });

  let filter = $state({ ...NO_FILTER });

  const all = $derived(actions.overlay(resource.data ?? []));
  const courses = $derived(courseOptions(all));
  const modules = $derived(moduleOptions(all));
  const shown = $derived(filterDeadlines(all, filter, actions.inPlace));
  const groups = $derived(groupByUrgency(shown, clock.minute, actions.inPlace));
  const filtering = $derived(filter.course !== '' || filter.module !== '' || filter.text !== '');

  async function load(): Promise<void> {
    const { showDone, showHidden } = filter;
    const list = await resource.load((signal) => api.deadlines(showDone, showHidden, signal));
    if (!list) return;
    actions.settle();
    // A course or type that no longer occurs would filter everything away unseen.
    if (filter.course && !courseOptions(list).includes(filter.course)) filter.course = '';
    if (filter.module && !list.some((d) => d.module === filter.module)) filter.module = '';
  }

  function clearFilters(): void {
    filter.course = '';
    filter.module = '';
    filter.text = '';
  }

  $effect(() => {
    void filter.showDone;
    void filter.showHidden;
    untrack(() => void load());
  });
  $effect(() => () => resource.cancel());
  reloadWhenStale(
    () => void load(),
    () => resource.loadedAt,
  );
</script>

<svelte:head><title>Deadlines · JKU Hub</title></svelte:head>

<header class="mb-6">
  <h1 class="large-title">Deadlines</h1>
  <p role="status" class="mt-1 min-h-[1.4em] text-[0.9375rem] text-soft">
    {#if resource.data}
      {shown.length === all.length
        ? `${all.length} ${all.length === 1 ? 'deadline' : 'deadlines'}`
        : `${shown.length} of ${all.length} deadlines`}
    {/if}
  </p>

  <form
    class="mt-3 flex flex-wrap items-center gap-x-2 gap-y-2"
    aria-label="Filters"
    onsubmit={(event) => event.preventDefault()}
  >
    <input
      type="search"
      class="field w-full rounded-full px-3.5 sm:w-56"
      placeholder="Title, course or LVA"
      aria-label="Search deadlines"
      bind:value={filter.text}
    />
    <select
      class="field min-w-0 flex-1 basis-32 sm:max-w-64 sm:flex-none sm:basis-auto"
      aria-label="Course"
      bind:value={filter.course}
    >
      <option value="">All courses</option>
      {#each courses as course (course)}<option value={course}>{course}</option>{/each}
    </select>
    <select
      class="field min-w-0 flex-1 basis-32 sm:flex-none sm:basis-auto"
      aria-label="Type"
      bind:value={filter.module}
    >
      <option value="">All types</option>
      {#each modules as module (module)}<option value={module}>{moduleLabel(module)}</option>{/each}
    </select>
    <label class="toggle btn btn-quiet gap-2">
      <input type="checkbox" class="size-4" bind:checked={filter.showDone} />
      Done and past
    </label>
    <label class="toggle btn btn-quiet gap-2">
      <input type="checkbox" class="size-4" bind:checked={filter.showHidden} />
      Hidden
    </label>
    {#if filtering}
      <button type="button" class="btn btn-quiet text-accent" onclick={clearFilters}>
        Clear filters
      </button>
    {/if}
  </form>
</header>

{#if resource.error}
  <div class="mb-4">
    <ErrorNotice
      title={resource.data ? 'Could not refresh.' : 'Could not load the deadlines.'}
      message={resource.error}
      note={resource.data && resource.loadedAt
        ? `Showing data from ${formatTime(resource.loadedAt)}.`
        : ''}
      onretry={load}
      busy={resource.pending}
    />
  </div>
{/if}

{#if resource.data}
  <div class="space-y-6" aria-busy={resource.pending}>
    {#each groups as group, i (group.urgency)}
      <section aria-labelledby="group-{group.urgency}">
        <h2
          id="group-{group.urgency}"
          class={['section-label mb-2', group.urgency === 'overdue' && 'text-bad']}
        >
          {group.label}
          <span class="ml-1 font-normal tracking-normal">{group.items.length}</span>
        </h2>
        <ul class="card grouped rise" style:--i={Math.min(i, 4)}>
          {#each group.items as deadline (deadline.id)}<DeadlineRow {deadline} {actions} />{/each}
        </ul>
      </section>
    {:else}
      <div class="card rise space-y-2 px-4 py-4 text-soft">
        {#if filtering && all.length > 0}
          <p>No deadline matches these filters.</p>
          <button type="button" class="btn" onclick={clearFilters}>Clear filters</button>
        {:else}
          <p>No open deadlines.</p>
        {/if}
      </div>
    {/each}
  </div>
{:else if resource.pending || !resource.error}
  <div class="card"><Skeleton lines={6} label="Loading deadlines…" /></div>
{/if}

<PatchErrors {actions} deadlines={all} />

<style>
  .toggle {
    color: var(--c-ink);
  }

  .toggle:has(input:checked) {
    background: var(--c-accent-wash);
    color: var(--c-accent);
  }

  @media (prefers-reduced-motion: no-preference) {
    .rise {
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
</style>
