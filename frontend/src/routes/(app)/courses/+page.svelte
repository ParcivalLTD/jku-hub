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
  import { externalUrl } from '#lib/links.ts';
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

<div class="mb-3 flex flex-wrap items-center gap-x-4 gap-y-2">
  <h1 class="text-xl font-semibold">
    Courses
    {#if shownTerm}
      <span class="ml-1 text-base font-normal text-soft">{termName(shownTerm) || shownTerm}</span>
    {/if}
  </h1>
  {#if terms.length > 0}
    <nav class="flex flex-wrap gap-1.5 sm:ml-auto" aria-label="Choose term">
      {#each terms as term (term)}
        {@const current = term === shownTerm}
        <a
          href={resolve(`/(app)/courses?term=${encodeURIComponent(term)}`)}
          class={['btn', current && 'border-accent bg-accent-wash font-semibold']}
          aria-current={current ? 'page' : undefined}
        >
          {term}
        </a>
      {/each}
    </nav>
  {/if}
</div>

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
      <ul class="card divide-y divide-line">
        {#each data.courses as course (course.key)}
          {@const next = course.next_event}
          <li class="@container px-4 py-3">
            <div
              class="grid gap-x-6 gap-y-1 @2xl:grid-cols-[minmax(0,1fr)_16rem] @3xl:grid-cols-[minmax(0,1fr)_19rem]"
            >
              <div class="min-w-0">
                <h2 class="font-medium wrap-anywhere">
                  <CourseLink courseKey={course.key}>{course.title}</CourseLink>
                </h2>
                <p class="text-sm wrap-anywhere text-faint">
                  {courseFacts({ ...course, term: '' })}
                </p>
                {#if course.lecturers.length > 0}
                  <p class="text-sm wrap-anywhere text-faint">{course.lecturers.join(', ')}</p>
                {/if}
                {#if externalUrl(course.moodle_url)}
                  <p class="text-sm">
                    <ExternalLink url={course.moodle_url} hint="{course.title}, opens in a new tab">
                      Moodle
                    </ExternalLink>
                  </p>
                {/if}
              </div>
              <div class="min-w-0 text-sm text-soft">
                {#if next}
                  <p>
                    <span class="text-faint">Next:</span>
                    <span class="font-medium text-ink tabular-nums">
                      {formatRelativeDay(dateKey(next.start), clock.today)},
                      {formatTimeRange(next.start, next.end)}
                    </span>
                    {#if roomName(next)}<span class="wrap-anywhere">· {roomName(next)}</span>{/if}
                  </p>
                {:else}
                  <p class="text-faint">No upcoming class known</p>
                {/if}
                {#if course.open_deadlines > 0}
                  <p>
                    <Icon name="clock" />
                    {course.open_deadlines} open
                    {course.open_deadlines === 1 ? 'deadline' : 'deadlines'}
                  </p>
                {/if}
                {#if course.grade}
                  <p>
                    <span class="text-faint">Grade:</span>
                    <span class="font-medium wrap-anywhere text-ink">{course.grade}</span>
                  </p>
                {/if}
              </div>
            </div>
          </li>
        {/each}
      </ul>
    {:else}
      <div class="card px-4 py-4 text-soft">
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
