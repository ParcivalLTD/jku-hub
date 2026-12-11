<script lang="ts">
  import { resolve } from '$app/paths';
  import { page } from '$app/state';
  import { untrack } from 'svelte';
  import { api } from '#lib/api/client.ts';
  import type { CoursesResponse } from '#lib/api/types.ts';
  import CourseLink from '#lib/components/CourseLink.svelte';
  import ErrorNotice from '#lib/components/ErrorNotice.svelte';
  import ExternalLink from '#lib/components/ExternalLink.svelte';
  import Icon from '#lib/components/Icon.svelte';
  import Skeleton from '#lib/components/Skeleton.svelte';
  import { courseFacts } from '#lib/courses.ts';
  import { roomName } from '#lib/events.ts';
  import { courseParam, externalUrl } from '#lib/links.ts';
  import { clock } from '#lib/state/clock.svelte.ts';
  import { reloadWhenStale } from '#lib/state/reload.svelte.ts';
  import { Resource } from '#lib/state/resource.svelte.ts';
  import { isTerm, termName } from '#lib/terms.ts';
  import { dateKey, formatRelativeDay, formatTime, formatTimeRange } from '#lib/time.ts';

  const resource = new Resource<CoursesResponse>();
  const data = $derived(resource.data);

  const inAddress = $derived(page.url.searchParams.get('term'));
  const badTerm = $derived(inAddress !== null && !isTerm(inAddress));
  /** null: the API picks the current term. */
  const requested = $derived(isTerm(inAddress) ? inAddress : null);
  /** Kept while another term is loading, so the switcher does not disappear. */
  let terms = $state.raw<string[]>([]);
  const shownTerm = $derived(data ? data.term : requested);
  async function load(): Promise<void> {
    const answer = await resource.load((signal) => api.courses(requested, signal));
    if (answer) terms = answer.terms;
  }

  $effect(() => {
    void requested;
    untrack(() => {
      // Never show one term's courses under another term's name.
      resource.reset();
      void load();
    });
  });
  $effect(() => () => resource.cancel());
  reloadWhenStale(
    () => void load(),
    () => resource.loadedAt,
  );
</script>

<svelte:head><title>Courses · JKU Hub</title></svelte:head>

<header class="mb-6 space-y-3">
  <div>
    <h1 class="large-title">Courses</h1>
    {#if shownTerm}
      <p class="text-[0.9375rem] text-soft">{termName(shownTerm) || shownTerm}</p>
    {/if}
  </div>
  {#if terms.length > 0}
    <nav class="glass segmented max-w-full flex-wrap" aria-label="Choose term">
      {#each terms as term (term)}
        {@const current = term === shownTerm}
        <a
          href={resolve(`/(app)/courses?term=${encodeURIComponent(term)}`)}
          aria-current={current ? 'page' : undefined}
        >
          {term}
        </a>
      {/each}
    </nav>
  {/if}
</header>

{#if badTerm}
  <p class="mb-3 text-sm text-soft">
    “{inAddress}” is not a term, so the current one is shown.
  </p>
{/if}

{#if resource.error}
  <div class="mb-3">
    <ErrorNotice
      title={data ? 'Could not refresh.' : 'Could not load the courses.'}
      message={resource.error}
      note={data && resource.loadedAt ? `Showing data from ${formatTime(resource.loadedAt)}.` : ''}
      onretry={load}
      busy={resource.pending}
    />
  </div>
{/if}

{#if data}
  <div aria-busy={resource.pending}>
    {#if data.courses.length > 0}
      <ul class="card grouped">
        {#each data.courses as course, i (course.key)}
          {@const next = course.next_event}
          <li class="course grouped-row rise" style:--i={Math.min(i, 8)}>
            <span class="mark" aria-hidden="true"><Icon name="calendar" /></span>
            <div class="min-w-0 flex-1">
              <h2 class="text-base font-medium wrap-anywhere">
                <CourseLink courseKey={course.key}>{course.title}</CourseLink>
              </h2>
              <p class="text-sm wrap-anywhere text-soft">
                {courseFacts({ ...course, term: '' })}
              </p>
              {#if course.lecturers.length > 0}
                <p class="text-sm wrap-anywhere text-soft">{course.lecturers.join(', ')}</p>
              {/if}
              <p class="text-sm text-soft">
                {#if next}
                  <span>Next:</span>
                  <span class="font-medium text-ink tabular-nums">
                    {formatRelativeDay(dateKey(next.start), clock.today)},
                    {formatTimeRange(next.start, next.end)}
                  </span>
                  {#if roomName(next)}<span class="wrap-anywhere">· {roomName(next)}</span>{/if}
                {:else}
                  No upcoming class known
                {/if}
              </p>
              {#if externalUrl(course.moodle_url)}
                <p class="text-sm">
                  <ExternalLink
                    url={course.moodle_url}
                    hint="{course.title}, opens in a new tab"
                    class="above"
                  >
                    Moodle
                  </ExternalLink>
                </p>
              {/if}
            </div>
            <div class="flex shrink-0 flex-col items-end gap-1 text-right">
              {#if course.open_deadlines > 0}
                <span class="capsule warn">
                  <Icon name="clock" />
                  {course.open_deadlines} open
                  {course.open_deadlines === 1 ? 'deadline' : 'deadlines'}
                </span>
              {/if}
              {#if course.grade}
                <span class="text-sm text-soft">
                  Grade: <span class="font-medium wrap-anywhere text-ink">{course.grade}</span>
                </span>
              {/if}
            </div>
            {#if courseParam(course.key)}
              <span class="text-soft" aria-hidden="true"><Icon name="right" /></span>
            {/if}
          </li>
        {/each}
      </ul>
    {:else}
      <div class="card px-5 py-4 text-soft">
        {#if data.terms.length > 0}
          <p>No courses in {shownTerm ?? 'this term'}.</p>
        {:else}
          <p>No courses yet. They appear here after the first successful sync with myJKU.</p>
        {/if}
      </div>
    {/if}
  </div>
{:else if resource.pending || !resource.error}
  <div class="card"><Skeleton lines={7} label="Loading courses…" /></div>
{/if}

<style>
  .course {
    --row-inset: 3.875rem;
    align-items: flex-start;
    padding-block: 0.75rem;

    /* The course link covers the whole row; the Moodle link stays on top of it. */
    & :global(a.title-link::after) {
      content: '';
      position: absolute;
      inset: 0;
    }

    & :global(.above) {
      position: relative;
      z-index: 1;
    }

    &:has(:global(a.title-link:hover)) {
      background: var(--c-sunken);
    }
  }

  .mark {
    display: grid;
    flex: none;
    place-items: center;
    width: 2rem;
    height: 2rem;
    border-radius: 9px;
    background: var(--c-accent-wash);
    color: var(--c-accent);
  }

  .capsule {
    display: inline-flex;
    align-items: center;
    gap: 0.25rem;
    padding: 0.125rem 0.5rem;
    border-radius: 8px;
    font-size: 0.75rem;
    font-weight: 600;
    white-space: nowrap;

    &.warn {
      background: var(--c-warn-wash);
      color: var(--c-warn);
    }
  }

  @media (prefers-reduced-motion: no-preference) {
    .rise {
      animation: rise 420ms cubic-bezier(0.2, 0.8, 0.2, 1) both;
      animation-delay: calc(var(--i, 0) * 25ms);
    }
  }

  @keyframes rise {
    from {
      opacity: 0;
      transform: translateY(8px);
    }
  }
</style>
