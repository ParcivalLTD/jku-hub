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
  <span class="text-sm text-faint">
    {value ? `As of ${formatDateTime(value, clock.today)}` : 'Not synced yet'}
  </span>
{/snippet}

<h1 class="mb-3 text-xl font-semibold">Grades</h1>

<div class="grid items-start gap-4 lg:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)]">
  <div class="space-y-4">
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
      <section aria-labelledby="average">
        <div class="mb-1.5 flex flex-wrap items-baseline justify-between gap-x-3">
          <h2 id="average" class="font-semibold">Average</h2>
          {@render asOf(grades.data.as_of)}
        </div>
        <div class="card flex flex-wrap gap-x-10 gap-y-3 px-4 py-3">
          <div class="min-w-0 space-y-0.5">
            {#if overall !== null}
              <p class="text-3xl leading-tight font-semibold">{overall}</p>
              <p class="text-sm text-faint">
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
                <tr class="text-left text-faint">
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
                    <td class="py-1 text-right text-faint">{averageBasis(average)}</td>
                  </tr>
                {/each}
              </tbody>
            </table>
          {/if}
        </div>
      </section>

      {#each groups as group, i (group.term)}
        <section aria-labelledby="term-{i}">
          <div class="mb-1.5 flex flex-wrap items-baseline gap-x-2">
            <h2 id="term-{i}" class="font-semibold">
              {group.term ?? 'No term'}
              <span class="font-normal text-faint">{termName(group.term)}</span>
            </h2>
          </div>
          <ul class="card divide-y divide-line overflow-hidden">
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
    {:else if grades.pending || !grades.error}
      <div class="card"><Skeleton lines={7} label="Loading grades…" /></div>
    {/if}
  </div>

  <div class="space-y-4">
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
      <section aria-labelledby="progress">
        <div class="mb-1.5 flex flex-wrap items-baseline justify-between gap-x-3">
          <h2 id="progress" class="font-semibold">Study progress</h2>
          {@render asOf(p.as_of)}
        </div>
        <div class="card divide-y divide-line">
          <div class="space-y-1.5 px-4 py-3">
            <p class="wrap-anywhere text-soft">
              {p.programme ?? 'Programme not known'}
              {#if p.version}<span class="text-faint">· Studienplan {p.version}</span>{/if}
            </p>
            <p class="text-2xl leading-tight font-semibold">{ectsOf(p.ects_done, p.ects_total)}</p>
            <EctsBar label="ECTS done overall" done={p.ects_done} total={p.ects_total} thick />
            {#if p.ects_total === null}
              <p class="text-sm text-soft">
                The required ECTS are not known until the curriculum has been read.
              </p>
            {/if}
            {@render unofficial()}
          </div>
          {#if p.steop}
            <p class="px-4 py-2.5 wrap-anywhere">
              <span class="font-medium">StEOP</span>
              <span class="text-soft">{steopText(p.steop)}</span>
            </p>
          {/if}
        </div>
      </section>

      <section aria-labelledby="modules">
        <h2 id="modules" class="mb-1.5 font-semibold">
          Curriculum modules
          <span class="font-normal text-faint">unofficial</span>
        </h2>
        {#if p.modules.length > 0}
          <ul class="card divide-y divide-line">
            {#each p.modules as module, i (i)}
              <li class="space-y-1 px-4 py-2.5">
                <div class="flex items-baseline gap-x-3">
                  <h3 class="min-w-0 flex-1 font-medium wrap-anywhere">{module.name}</h3>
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
          <h2 id="unmatched" class="mb-1.5 font-semibold">
            Not matched to the curriculum
            <span class="font-normal text-faint">{p.unmatched.length}</span>
          </h2>
          <p class="mb-1.5 text-sm text-soft">
            These positive grades match no entry of the curriculum, so no module contains them. They
            do count in the overall ECTS.
          </p>
          <ul class="card divide-y divide-line overflow-hidden">
            {#each p.unmatched as grade (grade.id)}<GradeRow {grade} showTerm />{/each}
          </ul>
        </section>
      {/if}
    {:else if progress.pending || !progress.error}
      <div class="card"><Skeleton lines={7} label="Loading progress…" /></div>
    {/if}
  </div>
</div>
