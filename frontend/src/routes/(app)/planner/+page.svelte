<script lang="ts">
  import { onMount, tick } from 'svelte';
  import { api, ApiError, errorMessage, isSilent } from '#lib/api/client.ts';
  import type { PlanCourse, Planner } from '#lib/api/types.ts';
  import CourseInfoDialog from '#lib/components/CourseInfoDialog.svelte';
  import CourseLink from '#lib/components/CourseLink.svelte';
  import ErrorNotice from '#lib/components/ErrorNotice.svelte';
  import Icon, { type IconName } from '#lib/components/Icon.svelte';
  import PlanBar from '#lib/components/PlanBar.svelte';
  import PlanDialog from '#lib/components/PlanDialog.svelte';
  import Skeleton from '#lib/components/Skeleton.svelte';
  import { formatEcts } from '#lib/grades.ts';
  import {
    courseLabel,
    LOCAL_PLAN,
    moduleEcts,
    OFFER_UNKNOWN,
    planByTerm,
    planEntries,
    planIndex,
    rowState,
    termChoices,
    totalPlanned,
    type PlanEntry,
    type RowState,
  } from '#lib/planner.ts';
  import { reloadWhenStale } from '#lib/state/reload.svelte.ts';
  import { Resource } from '#lib/state/resource.svelte.ts';
  import { termName } from '#lib/terms.ts';
  import { formatTime } from '#lib/time.ts';

  const resource = new Resource<Planner>();
  const data = $derived(resource.data);
  const entries = $derived(data ? planEntries(data) : []);
  const index = $derived(planIndex(entries));
  const byTerm = $derived(data ? planByTerm(data, entries) : []);

  /** The course in the plan dialog, with the element that gets the focus afterwards. */
  let planning = $state.raw<{ course: PlanCourse; entry: PlanEntry | null; focus: string } | null>(
    null,
  );
  let saving = $state<string | null>(null);
  let planError = $state<string | null>(null);
  let infoFor = $state.raw<PlanCourse | null>(null);
  let removing = $state<number | null>(null);
  let actionError = $state.raw<{ title: string; message: string } | null>(null);
  /** Read out after a change. */
  let notice = $state('');

  const STATE_ICONS: Record<RowState['kind'], IconName> = {
    done: 'check',
    current: 'clock',
    planned: 'calendar',
    open: 'circle',
    unknown: 'unknown',
  };

  function stateText(state: RowState): string {
    switch (state.kind) {
      case 'done':
        return 'Done';
      case 'current':
        return 'Current';
      case 'planned':
        return `Planned for ${state.entry.term}`;
      case 'open':
        return 'Open';
      case 'unknown':
        return 'Status unknown';
    }
  }

  async function load(): Promise<void> {
    await resource.load((signal) => api.planner(signal));
  }

  async function focusOn(id: string): Promise<void> {
    await tick();
    document.getElementById(id)?.focus();
  }

  function openPlan(course: PlanCourse, entry: PlanEntry | null, focus: string): void {
    planError = null;
    actionError = null;
    planning = { course, entry, focus };
  }

  function closePlan(): void {
    if (saving === null) planning = null;
  }

  async function choose(term: string): Promise<void> {
    if (!planning || saving !== null) return;
    const { course, entry, focus } = planning;
    saving = term;
    planError = null;
    try {
      if (entry) await api.movePlan(entry.id, term);
      else await api.plan({ term, title: course.title, course_type: course.course_type });
      planning = null;
      notice = entry
        ? `Moved “${courseLabel(course)}” to ${term}.`
        : `Planned “${courseLabel(course)}” for ${term}.`;
      await load();
      await focusOn(focus);
    } catch (error) {
      if (!isSilent(error)) planError = errorMessage(error);
      // Probably changed in another tab: show how it is now.
      if (error instanceof ApiError && (error.status === 404 || error.status === 409)) void load();
    } finally {
      saving = null;
    }
  }

  async function remove(entry: PlanEntry, focus: string): Promise<void> {
    if (removing !== null) return;
    removing = entry.id;
    actionError = null;
    try {
      await api.removePlan(entry.id);
      notice = `Removed “${courseLabel(entry.course)}” from the plan.`;
      await load();
      await focusOn(focus);
    } catch (error) {
      if (!isSilent(error)) {
        actionError = {
          title: `“${courseLabel(entry.course)}” was not removed from the plan.`,
          message: errorMessage(error),
        };
      }
      if (error instanceof ApiError && error.status === 404) void load();
    } finally {
      removing = null;
    }
  }

  reloadWhenStale(
    () => void load(),
    () => resource.loadedAt,
  );
  onMount(() => {
    void load();
    return () => resource.cancel();
  });
</script>

<svelte:head><title>Planner · JKU Hub</title></svelte:head>

{#snippet planButtons(entry: PlanEntry, focus: string)}
  <button
    type="button"
    class="btn"
    aria-haspopup="dialog"
    disabled={removing !== null}
    onclick={() => openPlan(entry.course, entry, focus)}
  >
    Move<span class="sr-only"> “{courseLabel(entry.course)}” to another term</span>
  </button>
  <button
    type="button"
    class="btn"
    disabled={removing !== null}
    onclick={() => remove(entry, focus)}
  >
    {removing === entry.id ? 'Removing…' : 'Remove'}
    <span class="sr-only"> “{courseLabel(entry.course)}” from the plan</span>
  </button>
{/snippet}

{#snippet courseRow(course: PlanCourse, rowId: string)}
  {@const state = rowState(course, index)}
  <li
    id={rowId}
    tabindex="-1"
    class="grid gap-x-3 gap-y-1.5 py-2 outline-none focus-visible:outline-2 sm:grid-cols-[minmax(0,1fr)_auto]"
  >
    <div class="min-w-0">
      <p class="wrap-anywhere">
        <CourseLink courseKey={course.course_key}>{course.title}</CourseLink>
        {#if course.course_type}<span class="text-faint">{course.course_type}</span>{/if}
      </p>
      <p class="flex flex-wrap items-center gap-x-3 text-sm">
        <span
          class={[
            'inline-flex items-center gap-1',
            state.kind === 'done' && 'text-accent',
            state.kind === 'current' && 'font-semibold',
            state.kind === 'planned' && 'font-semibold text-accent',
            (state.kind === 'open' || state.kind === 'unknown') && 'text-faint',
          ]}
        >
          <Icon name={STATE_ICONS[state.kind]} />{stateText(state)}
        </span>
        <span class="text-faint tabular-nums">{formatEcts(course.ects)}</span>
      </p>
    </div>
    <div class="flex flex-wrap gap-1.5 self-start sm:justify-end">
      {#if course.page_id !== null}
        <button type="button" class="btn" aria-haspopup="dialog" onclick={() => (infoFor = course)}>
          <Icon name="info" />Info<span class="sr-only">: {courseLabel(course)}</span>
        </button>
      {/if}
      {#if state.kind === 'open'}
        <button
          type="button"
          class="btn"
          aria-haspopup="dialog"
          onclick={() => openPlan(course, null, rowId)}
        >
          <Icon name="calendar" />Plan<span class="sr-only"> “{courseLabel(course)}”</span>
        </button>
      {:else if state.kind === 'planned'}
        {@render planButtons(state.entry, rowId)}
      {/if}
    </div>
  </li>
{/snippet}

<div class="mb-6">
  <h1 class="large-title">Planner</h1>
  {#if data?.programme}
    <p class="text-[0.9375rem] wrap-anywhere text-soft">
      {data.programme}
      {#if data.version}<span class="text-faint">· Studienplan {data.version}</span>{/if}
    </p>
  {/if}
</div>

<div class="mb-6 flex gap-2.5 rounded-2xl border border-line bg-accent-wash px-4 py-3 text-sm">
  <span class="pt-0.5 text-accent"><Icon name="info" size="1.1rem" /></span>
  <p>
    <strong class="font-semibold">{LOCAL_PLAN}</strong>
    It registers you for nothing. {OFFER_UNKNOWN} Check KUSSS for what is actually offered.
  </p>
</div>

<p role="status" class="sr-only">{notice}</p>

{#if resource.error}
  <div class="mb-3">
    <ErrorNotice
      title={data ? 'Could not refresh.' : 'Could not load the planner.'}
      message={resource.error}
      note={data && resource.loadedAt ? `Showing data from ${formatTime(resource.loadedAt)}.` : ''}
      onretry={load}
      busy={resource.pending}
    />
  </div>
{/if}

{#if actionError}
  <div class="mb-3">
    <ErrorNotice title={actionError.title} message={actionError.message} />
  </div>
{/if}

{#if data}
  {#if data.modules.length === 0}
    <div class="card px-4 py-4 text-soft">
      <p>
        The curriculum is not known yet, so there is nothing to plan. It is read after a successful
        sync with myJKU.
      </p>
    </div>
  {:else}
    <div class="grid items-start gap-5 lg:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
      <section aria-labelledby="modules" class="card widget">
        <div class="mb-1 flex flex-wrap items-baseline justify-between gap-x-3">
          <h2 id="modules" class="eyebrow"><Icon name="calendar" />Modules</h2>
          <p class="flex items-center gap-3 text-xs text-soft" aria-hidden="true">
            <span class="inline-flex items-center gap-1">
              <span class="inline-block h-2.5 w-4 rounded-sm bg-accent"></span>done
            </span>
            <span class="inline-flex items-center gap-1">
              <span class="planned-fill inline-block h-2.5 w-4 rounded-sm border border-accent"
              ></span>planned
            </span>
          </p>
        </div>
        <ul class="divide-y divide-line">
          {#each data.modules as module, m (m)}
            <li class="space-y-1.5 py-3">
              <h3 class="text-base font-medium wrap-anywhere">{module.name}</h3>
              <p class="text-sm text-soft tabular-nums">{moduleEcts(module)}</p>
              <PlanBar {module} />
              {#if module.courses.length > 0}
                <details class="pt-0.5">
                  <summary class="cursor-pointer text-sm text-soft">
                    {module.courses.length}
                    {module.courses.length === 1 ? 'course' : 'courses'}
                    <span class="sr-only">in {module.name}</span>
                  </summary>
                  <ul class="divide-y divide-line">
                    {#each module.courses as course, j (j)}
                      {@render courseRow(course, `row-${m}-${j}`)}
                    {/each}
                  </ul>
                </details>
              {:else}
                <p class="text-sm text-faint">No courses listed</p>
              {/if}
            </li>
          {/each}
        </ul>
      </section>

      <section aria-labelledby="plan" class="card widget lg:sticky lg:top-3" style:--i={1}>
        <h2 id="plan" tabindex="-1" class="eyebrow flex-wrap outline-none">
          <Icon name="clock" />Plan by term
          <span class="font-normal tracking-normal text-soft normal-case tabular-nums">
            {formatEcts(totalPlanned(data))} planned
          </span>
        </h2>
        <ol class="divide-y divide-line">
          {#each byTerm as row (row.term)}
            <li class="space-y-1 py-3">
              <div class="flex flex-wrap items-baseline gap-x-3">
                <h3 id="term-{row.term}" tabindex="-1" class="font-medium outline-none">
                  {row.term}
                  <span class="text-sm font-normal text-faint">{row.name}</span>
                  {#if row.term === data.current_term}
                    <span
                      class="rounded-lg bg-accent-wash px-2 py-0.5 text-xs font-semibold text-accent"
                    >
                      Current term
                    </span>
                  {/if}
                </h3>
                <p class="ml-auto text-sm text-soft tabular-nums">{formatEcts(row.ects)}</p>
              </div>
              {#if row.past}
                <p class="text-sm text-warn">
                  This term is over. Move or remove what is still planned for it.
                </p>
              {/if}
              {#if row.entries.length > 0}
                <ul class="space-y-1.5">
                  {#each row.entries as entry (entry.id)}
                    <li class="flex flex-wrap items-center gap-x-3 gap-y-1">
                      <span class="min-w-0 flex-1 basis-40 wrap-anywhere">
                        {courseLabel(entry.course)}
                        <span class="text-sm text-faint tabular-nums">
                          {formatEcts(entry.course.ects)}
                        </span>
                      </span>
                      <span class="flex gap-1.5">
                        {@render planButtons(entry, `term-${row.term}`)}
                      </span>
                    </li>
                  {/each}
                </ul>
              {:else}
                <p class="text-sm text-faint">Nothing planned</p>
              {/if}
            </li>
          {/each}
        </ol>
        <p class="mt-1.5 text-sm text-faint">
          {LOCAL_PLAN}
          {OFFER_UNKNOWN}
          {#if termName(data.current_term)}The current term is {termName(data.current_term)}.{/if}
        </p>
      </section>
    </div>
  {/if}
{:else if resource.pending || !resource.error}
  <div class="card"><Skeleton lines={8} label="Loading the planner…" /></div>
{/if}

<PlanDialog
  course={planning?.course ?? null}
  plannedFor={planning?.entry?.term ?? null}
  choices={data ? termChoices(data, planning?.entry?.term ?? null) : []}
  {saving}
  error={planError}
  onchoose={choose}
  onclose={closePlan}
/>
<CourseInfoDialog course={infoFor} onclose={() => (infoFor = null)} />

<style>
  .widget {
    border-radius: 24px;
    padding: 1.125rem 1.25rem;
    transition:
      --sheen 200ms ease,
      background-color 180ms ease,
      box-shadow 180ms ease,
      transform 220ms ease;
  }

  .eyebrow {
    display: flex;
    align-items: center;
    gap: 0.35rem;
    margin-bottom: 0.625rem;
    font-size: 0.75rem;
    font-weight: 600;
    letter-spacing: 0.04em;
    text-transform: uppercase;
    color: var(--c-accent);
  }

  @media (prefers-reduced-motion: no-preference) {
    .widget {
      animation: rise 420ms cubic-bezier(0.2, 0.8, 0.2, 1) both;
      animation-delay: calc(var(--i, 0) * 40ms);
    }

    @media (hover: hover) {
      .widget:hover {
        transform: translateY(-2px);
      }
    }
  }

  @keyframes rise {
    from {
      opacity: 0;
      transform: translateY(8px);
    }
  }
</style>
