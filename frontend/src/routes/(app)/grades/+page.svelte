<script lang="ts">
  import { onMount } from 'svelte';
  import { api } from '#lib/api/client.ts';
  import type { GradesResponse, Progress } from '#lib/api/types.ts';
  import CourseLink from '#lib/components/CourseLink.svelte';
  import EctsBar from '#lib/components/EctsBar.svelte';
  import ErrorNotice from '#lib/components/ErrorNotice.svelte';
  import GradeRow from '#lib/components/GradeRow.svelte';
  import Icon, { type IconName } from '#lib/components/Icon.svelte';
  import Skeleton from '#lib/components/Skeleton.svelte';
  import {
    averageBasis,
    courseCounts,
    courseStatusLabel,
    ectsOf,
    formatAverage,
    formatEcts,
    groupByTerm,
    isComplete,
    sortTermAverages,
    steopText,
    UNOFFICIAL,
  } from '#lib/grades.ts';
  import { clock } from '#lib/state/clock.svelte.ts';
  import { reloadWhenStale } from '#lib/state/reload.svelte.ts';
  import { Resource } from '#lib/state/resource.svelte.ts';
  import { termName } from '#lib/terms.ts';
  import { formatDateTime, formatTime } from '#lib/time.ts';

  // Two requests: a failure of one still leaves the other half of the page.
  const grades = new Resource<GradesResponse>();
  const progress = new Resource<Progress>();

  const groups = $derived(groupByTerm(grades.data?.grades ?? []));
  const termAverages = $derived(sortTermAverages(grades.data?.average_by_term ?? []));
  const overall = $derived(grades.data ? formatAverage(grades.data.average) : null);

  const COURSE_ICONS: Record<string, IconName> = {
    done: 'check',
    current: 'clock',
    open: 'circle',
  };

  async function loadGrades(): Promise<void> {
    await grades.load((signal) => api.grades(signal));
  }

  async function loadProgress(): Promise<void> {
    await progress.load((signal) => api.progress(signal));
  }

  function load(): void {
    void loadGrades();
    void loadProgress();
  }

  reloadWhenStale(load, () => {
    const times = [grades.loadedAt, progress.loadedAt].filter((t) => t !== null);
    return times.length > 0 ? Math.min(...times) : null;
  });
  onMount(() => {
    load();
    return () => {
      grades.cancel();
      progress.cancel();
    };
  });
</script>

<svelte:head><title>Grades · JKU Hub</title></svelte:head>

{#snippet unofficial()}
  <p class="text-sm text-soft"><Icon name="unknown" /> {UNOFFICIAL}</p>
{/snippet}

{#snippet asOf(value: string | null)}
  <span class="text-sm text-soft">
    {value ? `As of ${formatDateTime(value, clock.today)}` : 'Not synced yet'}
  </span>
{/snippet}

<header class="mb-6">
  <h1 class="large-title">Grades</h1>
  <p class="mt-1 min-h-[1.4em] text-[0.9375rem] text-soft">
    {#if grades.data}
      {grades.data.grades.length}
      {grades.data.grades.length === 1 ? 'grade' : 'grades'}
    {/if}
  </p>
</header>

<!-- The two summaries side by side at the top, the lists below them. -->
<div class="grid items-start gap-x-4 gap-y-6 lg:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)]">
  <div class="space-y-4 self-stretch">
    {#if grades.error}
      <ErrorNotice
        title={grades.data ? 'Could not refresh the grades.' : 'Could not load the grades.'}
        message={grades.error}
        note={grades.data && grades.loadedAt
          ? `Showing data from ${formatTime(grades.loadedAt)}.`
          : ''}
        onretry={loadGrades}
        busy={grades.pending}
      />
    {/if}

    {#if grades.data}
      <section aria-labelledby="average" class="summary card rise">
        <div class="flex flex-wrap items-center justify-between gap-x-3">
          <h2
            id="average"
            class="inline-flex items-center gap-1.5 text-xs font-semibold tracking-[0.04em] text-accent uppercase"
          >
            <Icon name="check" />Average
          </h2>
          {@render asOf(grades.data.as_of)}
        </div>
        <div class="mt-2 flex flex-wrap gap-x-10 gap-y-3">
          <div class="min-w-0 space-y-0.5">
            {#if overall !== null}
              <p class="text-[2.125rem] leading-tight font-bold tracking-[-0.02em]">{overall}</p>
              <p class="text-sm text-soft">
                Weighted by ECTS: {averageBasis(grades.data.average)}
              </p>
            {:else}
              <p class="text-soft">No grade counts for an average yet.</p>
            {/if}
            {@render unofficial()}
          </div>
          {#if termAverages.length > 0}
            <table class="min-w-0 flex-1 basis-56 self-start text-sm">
              <caption class="sr-only">Average by term. {UNOFFICIAL}.</caption>
              <thead>
                <tr class="text-left text-soft">
                  <th scope="col" class="py-0.5 pr-3 font-normal">Term</th>
                  <th scope="col" class="py-0.5 pr-3 text-right font-normal">Average</th>
                  <th scope="col" class="py-0.5 text-right font-normal">Based on</th>
                </tr>
              </thead>
              <tbody class="tabular-nums">
                {#each termAverages as { term, average } (term)}
                  <tr class="border-t border-line">
                    <th scope="row" class="py-1 pr-3 text-left font-medium">{term}</th>
                    <td class="py-1 pr-3 text-right font-semibold">
                      {formatAverage(average) ?? '–'}
                    </td>
                    <td class="py-1 text-right text-soft">{averageBasis(average)}</td>
                  </tr>
                {/each}
              </tbody>
            </table>
          {/if}
        </div>
      </section>
    {:else if grades.pending || !grades.error}
      <div class="card"><Skeleton lines={7} label="Loading grades…" /></div>
    {/if}
  </div>

  <div class="space-y-4 self-stretch">
    {#if progress.error}
      <ErrorNotice
        title={progress.data ? 'Could not refresh the progress.' : 'Could not load the progress.'}
        message={progress.error}
        note={progress.data && progress.loadedAt
          ? `Showing data from ${formatTime(progress.loadedAt)}.`
          : ''}
        onretry={loadProgress}
        busy={progress.pending}
      />
    {/if}

    {#if progress.data}
      {@const p = progress.data}
      <section aria-labelledby="progress" class="summary card rise" style:--i={1}>
        <div class="flex flex-wrap items-center justify-between gap-x-3">
          <h2
            id="progress"
            class="inline-flex items-center gap-1.5 text-xs font-semibold tracking-[0.04em] text-accent uppercase"
          >
            <Icon name="spark" />Study progress
          </h2>
          {@render asOf(p.as_of)}
        </div>
        <div class="mt-2 space-y-1.5">
          <p class="wrap-anywhere text-soft">
            {p.programme ?? 'Programme not known'}
            {#if p.version}<span>· Studienplan {p.version}</span>{/if}
          </p>
          <p class="text-[1.75rem] leading-tight font-bold tracking-[-0.01em]">
            {ectsOf(p.ects_done, p.ects_total)}
          </p>
          <EctsBar label="ECTS done overall" done={p.ects_done} total={p.ects_total} thick />
          {#if p.ects_total === null}
            <p class="text-sm text-soft">
              The required ECTS are not known until the curriculum has been read.
            </p>
          {/if}
          {@render unofficial()}
        </div>
        {#if p.steop}
          <p class="mt-3 border-t border-line pt-2.5 wrap-anywhere">
            <span class="font-medium">StEOP</span>
            <span class="text-soft">{steopText(p.steop)}</span>
          </p>
        {/if}
      </section>
    {:else if progress.pending || !progress.error}
      <div class="card"><Skeleton lines={7} label="Loading progress…" /></div>
    {/if}
  </div>

  <div class="space-y-6">
    {#if grades.data}
      {#each groups as group, i (group.term)}
        <section aria-labelledby="term-{i}">
          <h2 id="term-{i}" class="section-label mb-2">
            {group.term ?? 'No term'}
            <span class="ml-1 font-normal tracking-normal normal-case">{termName(group.term)}</span>
          </h2>
          <ul class="card grouped rise" style:--i={Math.min(i + 2, 4)}>
            {#each group.grades as grade (grade.id)}<GradeRow {grade} />{/each}
          </ul>
        </section>
      {:else}
        <div class="card px-4 py-4 text-soft">
          <p>
            {grades.data.as_of
              ? 'No grades yet.'
              : 'No grades yet. They appear here after the first successful sync with myJKU.'}
          </p>
        </div>
      {/each}
    {/if}
  </div>

  <div class="space-y-6">
    {#if progress.data}
      {@const p = progress.data}
      <section aria-labelledby="modules">
        <h2 id="modules" class="section-label mb-2">
          Curriculum modules
          <span class="ml-1 font-normal tracking-normal normal-case">unofficial</span>
        </h2>
        {#if p.modules.length > 0}
          <ul class="card grouped rise" style:--i={2}>
            {#each p.modules as module, i (i)}
              <li class="grouped-row block space-y-1.5">
                <div class="flex items-baseline gap-x-3">
                  <h3 class="min-w-0 flex-1 text-base font-medium wrap-anywhere">{module.name}</h3>
                  <p class="text-sm whitespace-nowrap text-soft tabular-nums">
                    {#if isComplete(module)}
                      <span class="text-accent"><Icon name="check" /></span>
                      <span class="sr-only">Complete:</span>
                    {/if}
                    {ectsOf(module.ects_done, module.ects_required)}
                  </p>
                </div>
                <EctsBar
                  label="ECTS done in {module.name}"
                  done={module.ects_done}
                  total={module.ects_required}
                />
                {#if module.courses.length > 0}
                  <details class="pt-1">
                    <summary class="cursor-pointer text-sm text-soft">
                      Courses: {courseCounts(module)}
                      <span class="sr-only">in {module.name}</span>
                    </summary>
                    <ul class="space-y-1 py-1.5 text-sm">
                      {#each module.courses as course, j (j)}
                        <li
                          class="grid grid-cols-[5.5rem_minmax(0,1fr)_auto] items-baseline gap-x-3"
                        >
                          <span
                            class={[
                              'inline-flex items-center gap-1',
                              course.status === 'done' && 'text-accent',
                              course.status === 'current' && 'font-semibold',
                              course.status === 'open' && 'text-faint',
                            ]}
                          >
                            <Icon name={COURSE_ICONS[course.status] ?? 'unknown'} />
                            {courseStatusLabel(course.status)}
                          </span>
                          <span class="min-w-0 wrap-anywhere">
                            <CourseLink courseKey={course.course_key}>{course.title}</CourseLink>
                            {#if course.course_type}
                              <span class="text-faint">{course.course_type}</span>
                            {/if}
                          </span>
                          <span class="whitespace-nowrap text-faint tabular-nums">
                            {formatEcts(course.ects)}
                          </span>
                        </li>
                      {/each}
                    </ul>
                  </details>
                {:else}
                  <p class="text-sm text-faint">No courses listed</p>
                {/if}
              </li>
            {/each}
          </ul>
        {:else}
          <div class="card px-4 py-3 text-soft"><p>The curriculum is not known yet.</p></div>
        {/if}
      </section>

      {#if p.unmatched.length > 0}
        <section aria-labelledby="unmatched">
          <h2 id="unmatched" class="section-label mb-2">
            Not matched to the curriculum
            <span class="ml-1 font-normal tracking-normal">{p.unmatched.length}</span>
          </h2>
          <p class="mb-2 px-4 text-sm text-soft">
            These positive grades match no entry of the curriculum, so no module contains them. They
            do count in the overall ECTS.
          </p>
          <ul class="card grouped rise" style:--i={3}>
            {#each p.unmatched as grade (grade.id)}<GradeRow {grade} showTerm />{/each}
          </ul>
        </section>
      {/if}
    {/if}
  </div>
</div>

<style>
  /* A summary widget: more room and rounder corners than a list card. */
  .summary {
    height: 100%;
    padding: 1.125rem 1.25rem;
    border-radius: 24px;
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
