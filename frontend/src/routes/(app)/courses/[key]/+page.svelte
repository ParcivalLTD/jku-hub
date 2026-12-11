<script lang="ts">
  import { resolve } from '$app/paths';
  import { page } from '$app/state';
  import { untrack } from 'svelte';
  import { api } from '#lib/api/client.ts';
  import type { CourseDetail, Exam } from '#lib/api/types.ts';
  import CourseFiles from '#lib/components/CourseFiles.svelte';
  import DateRow from '#lib/components/DateRow.svelte';
  import DeadlineRow from '#lib/components/DeadlineRow.svelte';
  import ErrorNotice from '#lib/components/ErrorNotice.svelte';
  import ExamItem from '#lib/components/ExamItem.svelte';
  import ExternalLink from '#lib/components/ExternalLink.svelte';
  import GradeRow from '#lib/components/GradeRow.svelte';
  import Icon from '#lib/components/Icon.svelte';
  import NextClass from '#lib/components/NextClass.svelte';
  import PatchErrors from '#lib/components/PatchErrors.svelte';
  import RegisterDialog from '#lib/components/RegisterDialog.svelte';
  import Skeleton from '#lib/components/Skeleton.svelte';
  import {
    activityLabel,
    countNew,
    courseFacts,
    filledSections,
    splitDeadlines,
    splitEvents,
  } from '#lib/courses.ts';
  import { replaceDeadline } from '#lib/deadlines.ts';
  import { splitExams } from '#lib/exams.ts';
  import { externalUrl } from '#lib/links.ts';
  import { clock } from '#lib/state/clock.svelte.ts';
  import { DeadlineActions } from '#lib/state/deadline-actions.svelte.ts';
  import { reloadWhenStale } from '#lib/state/reload.svelte.ts';
  import { Resource } from '#lib/state/resource.svelte.ts';
  import { formatDateTime, formatTime } from '#lib/time.ts';

  const key = $derived(page.params['key'] ?? '');

  const resource = new Resource<CourseDetail>();
  const data = $derived(resource.data);
  const notFound = $derived(data === null && resource.errorStatus === 404);

  const actions = new DeadlineActions((saved) => {
    if (!resource.data) return;
    resource.data = {
      ...resource.data,
      deadlines: replaceDeadline(resource.data.deadlines, saved),
    };
  });
  const allDeadlines = $derived(actions.overlay(data?.deadlines ?? []));
  const deadlines = $derived(splitDeadlines(allDeadlines, clock.minute, actions.inPlace));
  const dates = $derived(splitEvents(data?.events ?? [], clock.minute));
  const exams = $derived(splitExams(data?.exams ?? [], clock.minute));
  const sections = $derived(filledSections(data?.sections ?? []));
  const newCount = $derived(countNew(sections));

  let registering = $state.raw<Exam | null>(null);

  function register(exam: Exam): void {
    registering = exam;
  }

  async function load(): Promise<void> {
    if (await resource.load((signal) => api.course(key, signal))) actions.settle();
  }

  $effect(() => {
    void key;
    untrack(() => {
      // Never show one course's data under another course's address.
      resource.reset();
      registering = null;
      void load();
    });
  });
  $effect(() => () => resource.cancel());
  reloadWhenStale(
    () => void load(),
    () => resource.loadedAt,
  );
</script>

<svelte:head><title>{data?.title ?? 'Course'} · JKU Hub</title></svelte:head>

<p class="mb-1 text-sm">
  <a
    class="link inline-flex items-center gap-1"
    href={resolve(data ? `/(app)/courses?term=${encodeURIComponent(data.term)}` : '/(app)/courses')}
  >
    <Icon name="left" />{data ? `Courses ${data.term}` : 'Courses'}
  </a>
</p>

{#if notFound}
  <h1 class="large-title mb-4">Unknown course</h1>
  <div class="card space-y-2 px-5 py-4 text-soft">
    <p class="wrap-anywhere">JKU Hub knows no course “{key}”.</p>
    <p>It may appear after the next sync with myJKU.</p>
  </div>
{:else if resource.error}
  <div class="mb-3">
    <ErrorNotice
      title={data ? 'Could not refresh.' : 'Could not load this course.'}
      message={resource.error}
      note={data && resource.loadedAt ? `Showing data from ${formatTime(resource.loadedAt)}.` : ''}
      onretry={load}
      busy={resource.pending}
    />
  </div>
{/if}

{#if data}
  {@const facts = courseFacts(data)}
  <header class="card widget mb-6 space-y-1">
    <p class="eyebrow"><Icon name="calendar" />Course</p>
    <h1 class="large-title wrap-anywhere">{data.title}</h1>
    {#if facts}<p class="text-[0.9375rem] wrap-anywhere text-soft">{facts}</p>{/if}
    {#if data.lecturers.length > 0}
      <p class="text-sm wrap-anywhere text-faint">{data.lecturers.join(', ')}</p>
    {/if}
    {#if externalUrl(data.moodle_url)}
      <p class="text-sm">
        <ExternalLink url={data.moodle_url} hint="opens in a new tab">
          <span class="inline-flex items-center gap-1">
            Open in Moodle<Icon name="external" size="0.8em" />
          </span>
        </ExternalLink>
      </p>
    {/if}
  </header>

  <div
    class="grid items-start gap-6 lg:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)]"
    aria-busy={resource.pending}
  >
    <div class="space-y-6">
      <NextClass today={data.events} nextEvent={data.next_event} linked={false} />

      <section aria-labelledby="deadlines">
        <h2 id="deadlines" class="section-label mb-2">Deadlines</h2>
        <div class="card grouped">
          {#if deadlines.open.length > 0}
            <ul class="divide-y divide-line">
              {#each deadlines.open as deadline (deadline.id)}
                <DeadlineRow {deadline} {actions} showCourse={false} />
              {/each}
            </ul>
          {:else}
            <p class="px-4 py-3 text-soft">No open deadlines.</p>
          {/if}
          {#if deadlines.closed.length > 0}
            <details class="border-t border-line">
              <summary class="cursor-pointer px-4 py-2 text-sm text-soft">
                Done, past or hidden ({deadlines.closed.length})
              </summary>
              <ul class="divide-y divide-line border-t border-line">
                {#each deadlines.closed as deadline (deadline.id)}
                  <DeadlineRow {deadline} {actions} showCourse={false} />
                {/each}
              </ul>
            </details>
          {/if}
        </div>
      </section>

      <section aria-labelledby="exams">
        <h2 id="exams" class="section-label mb-2">Exams</h2>
        <div class="card grouped">
          {#if exams.upcoming.length > 0}
            <ul class="divide-y divide-line">
              {#each exams.upcoming as exam (exam.id)}
                <ExamItem {exam} linked={false} onregister={register} />
              {/each}
            </ul>
          {:else}
            <p class="px-4 py-3 text-soft">No upcoming exams known.</p>
          {/if}
          {#if exams.past.length > 0}
            <details class="border-t border-line">
              <summary class="cursor-pointer px-4 py-2 text-sm text-soft">
                Past exams ({exams.past.length})
              </summary>
              <ul class="divide-y divide-line border-t border-line">
                {#each exams.past as exam (exam.id)}
                  <ExamItem {exam} linked={false} onregister={register} />
                {/each}
              </ul>
            </details>
          {/if}
        </div>
      </section>

      <section aria-labelledby="grades">
        <h2 id="grades" class="section-label mb-2">
          {data.grades.length > 1 ? 'Grades' : 'Grade'}
        </h2>
        <div class="card grouped">
          {#if data.grades.length > 0}
            <ul class="divide-y divide-line">
              {#each data.grades as grade (grade.id)}
                <GradeRow {grade} linked={false} showTerm />
              {/each}
            </ul>
          {:else}
            <p class="px-4 py-3 text-soft">No grade yet.</p>
          {/if}
        </div>
      </section>
    </div>

    <div class="space-y-6">
      <section aria-labelledby="moodle">
        <div class="mb-2 flex flex-wrap items-baseline gap-x-3 px-4">
          <h2 id="moodle" class="section-label px-0">Moodle</h2>
          {#if newCount > 0}
            <span class="capsule">{newCount} new</span>
          {/if}
          <span class="ml-auto text-sm text-faint">
            {data.content_as_of
              ? `As of ${formatDateTime(data.content_as_of, clock.today)}`
              : 'Not synced yet'}
          </span>
        </div>
        <div class="card grouped divide-y divide-line">
          {#each sections as section, i (i)}
            <section class="px-4 py-2.5" aria-labelledby="section-{i}">
              <h3 id="section-{i}" class="mb-1 text-sm font-semibold wrap-anywhere text-soft">
                {section.title ?? 'Section without a name'}
              </h3>
              <ul class="space-y-1">
                {#each section.activities as activity (activity.id)}
                  <li class="flex items-baseline gap-x-3">
                    <span class="w-24 shrink-0 text-sm wrap-anywhere text-faint">
                      {activityLabel(activity.module)}
                    </span>
                    <span class="min-w-0 wrap-anywhere">
                      <ExternalLink url={activity.url} hint="opens Moodle in a new tab">
                        {activity.name}
                      </ExternalLink>
                      {#if activity.is_new}
                        <span
                          class="ml-1.5 inline-flex items-center gap-0.5 text-xs font-semibold whitespace-nowrap text-accent"
                        >
                          <Icon name="plus" />New<span class="sr-only">
                            since {formatDateTime(activity.first_seen_at, clock.today)}
                          </span>
                        </span>
                      {/if}
                    </span>
                  </li>
                {/each}
              </ul>
            </section>
          {:else}
            <p class="px-4 py-3 text-soft">
              {data.content_as_of
                ? 'No Moodle activities in this course.'
                : 'The Moodle contents of this course have not been synced yet.'}
            </p>
          {/each}
        </div>
      </section>

      <!-- Shown only for a course with a Moodle course; a new one for each course. -->
      {#key data.key}
        <CourseFiles courseKey={data.key} />
      {/key}

      <section aria-labelledby="dates">
        <h2 id="dates" class="section-label mb-2">
          All dates <span class="font-normal text-faint">{data.events.length}</span>
        </h2>
        <div class="card grouped">
          {#if dates.upcoming.length > 0}
            <ul class="divide-y divide-line">
              {#each dates.upcoming as event (event.id)}
                <DateRow {event} course={data} />
              {/each}
            </ul>
          {:else}
            <p class="px-4 py-3 text-soft">No upcoming dates.</p>
          {/if}
          {#if dates.past.length > 0}
            <details class="border-t border-line">
              <summary class="cursor-pointer px-4 py-2 text-sm text-soft">
                Past dates ({dates.past.length})
              </summary>
              <ul class="divide-y divide-line border-t border-line">
                {#each dates.past as event (event.id)}
                  <DateRow {event} course={data} />
                {/each}
              </ul>
            </details>
          {/if}
        </div>
      </section>
    </div>
  </div>
{:else if resource.pending || !resource.error}
  <div class="grid gap-4 lg:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)]">
    <div class="card"><Skeleton lines={6} label="Loading course…" /></div>
    <div class="card"><Skeleton lines={6} label="Loading course…" /></div>
  </div>
{/if}

<RegisterDialog exam={registering} onclose={() => (registering = null)} />
<PatchErrors {actions} deadlines={allDeadlines} />

<style>
  .widget {
    border-radius: 24px;
    padding: 1.25rem;
  }

  .eyebrow {
    display: flex;
    align-items: center;
    gap: 0.35rem;
    font-size: 0.75rem;
    font-weight: 600;
    letter-spacing: 0.04em;
    text-transform: uppercase;
    color: var(--c-accent);
  }

  .capsule {
    padding: 0.125rem 0.5rem;
    border-radius: 8px;
    background: var(--c-accent-wash);
    color: var(--c-accent);
    font-size: 0.75rem;
    font-weight: 600;
  }

  @media (prefers-reduced-motion: no-preference) {
    .widget {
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
