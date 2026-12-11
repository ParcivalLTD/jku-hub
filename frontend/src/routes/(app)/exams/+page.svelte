<script lang="ts">
  import { onMount } from 'svelte';
  import { api } from '#lib/api/client.ts';
  import type { Exam, ExamsResponse } from '#lib/api/types.ts';
  import ErrorNotice from '#lib/components/ErrorNotice.svelte';
  import ExamItem from '#lib/components/ExamItem.svelte';
  import RegisterDialog from '#lib/components/RegisterDialog.svelte';
  import Skeleton from '#lib/components/Skeleton.svelte';
  import { pastExams, splitExams } from '#lib/exams.ts';
  import { clock } from '#lib/state/clock.svelte.ts';
  import { reloadWhenStale } from '#lib/state/reload.svelte.ts';
  import { Resource } from '#lib/state/resource.svelte.ts';
  import { termName } from '#lib/terms.ts';
  import { formatDateTime, formatMoment, formatTime, hasBegun, hasPassed } from '#lib/time.ts';

  const resource = new Resource<ExamsResponse>();
  const data = $derived(resource.data);
  /** The API also lists what ended a few hours ago, and the page stays open. */
  const upcoming = $derived(splitExams(data?.exams ?? [], clock.minute).upcoming);
  /** Only loaded when asked for. */
  const history = new Resource<ExamsResponse>();
  let showPast = $state(false);
  const past = $derived(pastExams(history.data?.exams ?? [], upcoming, clock.minute));

  let registering = $state.raw<Exam | null>(null);

  function register(exam: Exam): void {
    registering = exam;
  }

  async function load(): Promise<void> {
    await resource.load((signal) => api.exams(false, signal));
  }

  async function loadPast(): Promise<void> {
    await history.load((signal) => api.exams(true, signal));
  }

  function togglePast(checked: boolean): void {
    showPast = checked;
    if (checked) void loadPast();
    else history.reset();
  }

  reloadWhenStale(
    () => {
      void load();
      if (showPast) void loadPast();
    },
    () => resource.loadedAt,
  );
  onMount(() => {
    void load();
    return () => {
      resource.cancel();
      history.cancel();
    };
  });
</script>

<svelte:head><title>Exams · JKU Hub</title></svelte:head>

<header class="mb-6">
  <h1 class="large-title">Exams</h1>
  <p class="mt-1 min-h-[1.4em] text-[0.9375rem] text-soft">
    {#if data}
      {data.as_of ? `As of ${formatDateTime(data.as_of, clock.today)}` : 'Not synced yet'}
    {/if}
  </p>
  {#if data}
    <label class="toggle btn btn-quiet mt-3 gap-2">
      <input
        type="checkbox"
        class="size-4"
        checked={showPast}
        onchange={(event) => togglePast(event.currentTarget.checked)}
      />
      Show past exams
    </label>
  {/if}
</header>

{#if resource.error}
  <div class="mb-4">
    <ErrorNotice
      title={data ? 'Could not refresh.' : 'Could not load the exams.'}
      message={resource.error}
      note={data && resource.loadedAt ? `Showing data from ${formatTime(resource.loadedAt)}.` : ''}
      onretry={load}
      busy={resource.pending}
    />
  </div>
{/if}

{#if data}
  <div
    class="grid items-start gap-x-4 gap-y-6 lg:grid-cols-[minmax(0,1fr)_19rem]"
    aria-busy={resource.pending}
  >
    <div class="space-y-6">
      <section aria-labelledby="upcoming">
        <h2 id="upcoming" class="section-label mb-2">
          Upcoming <span class="ml-1 font-normal tracking-normal">{upcoming.length}</span>
        </h2>
        <div class="card rise overflow-hidden">
          {#if upcoming.length > 0}
            <ul class="grouped">
              {#each upcoming as exam (exam.id)}
                <ExamItem {exam} onregister={register} />
              {/each}
            </ul>
          {:else}
            <p class="px-4 py-3 text-soft">
              {data.as_of
                ? 'No upcoming exams known.'
                : 'No exams yet. They appear here after the first successful sync with myJKU.'}
            </p>
          {/if}
        </div>
      </section>

      {#if showPast}
        <section aria-labelledby="past">
          <h2 id="past" class="section-label mb-2">Past</h2>
          {#if history.error}
            <div class="mb-3">
              <ErrorNotice
                title="Could not load the past exams."
                message={history.error}
                onretry={loadPast}
                busy={history.pending}
              />
            </div>
          {/if}
          <div class="card rise overflow-hidden">
            {#if past.length > 0}
              <ul class="grouped">
                {#each past as exam (exam.id)}<ExamItem {exam} onregister={register} />{/each}
              </ul>
            {:else if history.data}
              <p class="px-4 py-3 text-soft">No past exams known.</p>
            {:else if !history.error}
              <Skeleton lines={3} label="Loading past exams…" />
            {/if}
          </div>
        </section>
      {/if}
    </div>

    <section aria-labelledby="term-dates">
      <h2 id="term-dates" class="section-label mb-2">Term dates</h2>
      <div class="card rise" style:--i={2}>
        {#if data.term_dates.length > 0}
          <ul class="grouped">
            {#each data.term_dates as dates, i (i)}
              {@const running = hasBegun(dates.start, clock.minute)}
              <li class="grouped-row block">
                <p class="flex flex-wrap items-center gap-x-2">
                  <span class="text-base font-medium wrap-anywhere">{dates.label}</span>
                  {#if running && !hasPassed(dates.end, clock.minute)}
                    <span
                      class="rounded-lg bg-accent-wash px-[0.4375rem] text-xs leading-5 font-semibold text-accent"
                    >
                      Now
                    </span>
                  {/if}
                </p>
                <p class="text-sm text-soft tabular-nums">
                  {formatMoment(dates.start, clock.today)} – {formatMoment(dates.end, clock.today)}
                </p>
                <p class="text-sm text-soft">{termName(dates.term) || dates.term}</p>
              </li>
            {/each}
          </ul>
        {:else}
          <p class="px-4 py-3 text-soft">No running or coming term dates known.</p>
        {/if}
      </div>
    </section>
  </div>
{:else if resource.pending || !resource.error}
  <div class="grid gap-4 lg:grid-cols-[minmax(0,1fr)_19rem]">
    <div class="card"><Skeleton lines={7} label="Loading exams…" /></div>
    <div class="card"><Skeleton lines={4} label="Loading term dates…" /></div>
  </div>
{/if}

<RegisterDialog exam={registering} onclose={() => (registering = null)} />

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
