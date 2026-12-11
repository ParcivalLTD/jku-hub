<script lang="ts">
  import { onMount } from 'svelte';
  import { api, errorMessage, isSilent } from '#lib/api/client.ts';
  import type { CoursesResponse, StartBody, StudySession } from '#lib/api/types.ts';
  import CourseLink from '#lib/components/CourseLink.svelte';
  import Dialog from '#lib/components/Dialog.svelte';
  import ErrorNotice from '#lib/components/ErrorNotice.svelte';
  import Icon from '#lib/components/Icon.svelte';
  import Skeleton from '#lib/components/Skeleton.svelte';
  import { clock } from '#lib/state/clock.svelte.ts';
  import { pomodoro } from '#lib/state/pomodoro.svelte.ts';
  import { reloadWhenStale } from '#lib/state/reload.svelte.ts';
  import { Resource } from '#lib/state/resource.svelte.ts';
  import { studyTimer } from '#lib/state/timer.svelte.ts';
  import {
    clampMinutes,
    courseBars,
    dayBars,
    elapsedMs,
    FOCUS_RANGE,
    formatClock,
    formatMinutes,
    MAX_SESSION_MS,
    REST_RANGE,
    sessionLength,
    sessionTitle,
    totalMinutes,
  } from '#lib/timer.ts';
  import {
    formatDateTime,
    formatRange,
    formatRelativeDay,
    formatTime,
    weekdayName,
  } from '#lib/time.ts';

  const resource = studyTimer.resource;
  const data = $derived(resource.data);
  const running = $derived(studyTimer.running);
  const elapsed = $derived(running ? elapsedMs(running.started_at, clock.now) : 0);

  // -- start ----------------------------------------------------------------------------------
  const courses = new Resource<CoursesResponse>();
  let courseKey = $state('');
  let note = $state('');

  async function begin(event: SubmitEvent): Promise<void> {
    event.preventDefault();
    const body: StartBody = {};
    if (courseKey) body.course_key = courseKey;
    if (note.trim()) body.note = note.trim();
    await studyTimer.begin(body);
    if (!studyTimer.actionError) note = '';
  }

  // -- delete ---------------------------------------------------------------------------------
  let deleting = $state.raw<StudySession | null>(null);
  let deleteBusy = $state(false);
  let deleteError = $state<string | null>(null);
  let notice = $state('');

  function askDelete(session: StudySession): void {
    deleteError = null;
    deleting = session;
  }

  function closeDelete(): void {
    if (!deleteBusy) deleting = null;
  }

  async function confirmDelete(): Promise<void> {
    const session = deleting;
    if (!session || deleteBusy) return;
    deleteBusy = true;
    deleteError = null;
    try {
      await api.deleteSession(session.id);
      deleting = null;
      notice = `Deleted the session “${sessionTitle(session)}”.`;
      await studyTimer.refresh();
      document.getElementById('sessions')?.focus();
    } catch (error) {
      if (!isSilent(error)) deleteError = errorMessage(error);
    } finally {
      deleteBusy = false;
    }
  }

  function when(session: StudySession): string {
    return session.ended_at
      ? formatRange(session.started_at, session.ended_at, clock.today)
      : `Since ${formatDateTime(session.started_at, clock.today)}`;
  }

  // -- pomodoro -------------------------------------------------------------------------------
  function setMinutes(field: 'focus' | 'rest', input: HTMLInputElement): void {
    const value = clampMinutes(input.value, field === 'focus' ? FOCUS_RANGE : REST_RANGE);
    if (value === null) {
      input.value = String(pomodoro.settings[field]);
      return;
    }
    input.value = String(value);
    pomodoro.change({ [field]: value });
  }

  reloadWhenStale(
    () => void studyTimer.refresh(),
    () => resource.loadedAt,
  );
  onMount(() => {
    void studyTimer.refresh();
    void courses.load((signal) => api.courses(null, signal));
    return () => courses.cancel();
  });
</script>

<svelte:head><title>Study timer · JKU Hub</title></svelte:head>

<h1 class="large-title mb-6">Study timer</h1>

<p role="status" class="sr-only">{notice}</p>

{#if resource.error}
  <div class="mb-3">
    <ErrorNotice
      title={data ? 'Could not refresh.' : 'Could not load the study timer.'}
      message={resource.error}
      note={data && resource.loadedAt ? `Showing data from ${formatTime(resource.loadedAt)}.` : ''}
      onretry={() => void studyTimer.refresh()}
      busy={resource.pending}
    />
  </div>
{/if}

{#if data}
  <div class="grid items-start gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
    <div class="space-y-5">
      <section aria-labelledby="session" class="card widget">
        <h2 id="session" class="eyebrow"><Icon name="clock" />Study session</h2>
        <div class="space-y-3">
          {#if studyTimer.actionError}
            <ErrorNotice title="" message={studyTimer.actionError} />
          {/if}
          {#if running}
            <div class="flex flex-wrap items-end justify-between gap-3">
              <div class="min-w-0">
                <p class="text-sm text-faint">Running</p>
                <p role="timer" class="readout text-6xl leading-tight font-semibold tabular-nums">
                  {formatClock(elapsed)}
                </p>
                <p class="font-medium wrap-anywhere">
                  <CourseLink courseKey={running.course_key}>{sessionTitle(running)}</CourseLink>
                </p>
                {#if running.note}<p class="text-sm wrap-anywhere text-soft">{running.note}</p>{/if}
                <p class="text-sm text-faint">
                  Started {formatDateTime(running.started_at, clock.today)}
                </p>
              </div>
              <button
                type="button"
                class="btn btn-primary"
                disabled={studyTimer.busy !== null}
                onclick={() => studyTimer.stop()}
              >
                <Icon name="stop" />{studyTimer.busy === 'stop' ? 'Stopping…' : 'Stop'}
              </button>
            </div>
            {#if elapsed > MAX_SESSION_MS}
              <p class="flex gap-2 rounded-lg bg-warn-wash px-3 py-2 text-sm">
                <span class="pt-0.5 text-warn"><Icon name="alert" /></span>
                Running for more than 12 hours. When it is stopped, it counts as 12 hours.
              </p>
            {/if}
          {:else}
            <form class="space-y-3" onsubmit={begin}>
              <div class="space-y-1">
                <label for="timer-course" class="block text-sm font-medium">Course</label>
                <select id="timer-course" class="field w-full" bind:value={courseKey}>
                  <option value="">No course</option>
                  {#each courses.data?.courses ?? [] as course (course.key)}
                    <option value={course.key}>
                      {course.title}{course.course_type ? ` ${course.course_type}` : ''}
                    </option>
                  {/each}
                </select>
                {#if courses.error}
                  <p class="text-sm text-soft">The courses could not be loaded.</p>
                {/if}
              </div>
              <div class="space-y-1">
                <label for="timer-note" class="block text-sm font-medium">
                  Note <span class="font-normal text-faint">(optional)</span>
                </label>
                <input
                  id="timer-note"
                  type="text"
                  class="field w-full"
                  maxlength="200"
                  autocomplete="off"
                  bind:value={note}
                />
              </div>
              <button type="submit" class="btn btn-primary" disabled={studyTimer.busy !== null}>
                <Icon name="play" />{studyTimer.busy === 'start' ? 'Starting…' : 'Start'}
              </button>
            </form>
          {/if}
          <p class="text-sm text-faint">
            Study times are kept only in JKU Hub. The clock keeps running when you close this page.
          </p>
        </div>
      </section>

      <section aria-labelledby="pomodoro" class="card widget" style:--i={1}>
        <h2 id="pomodoro" class="eyebrow"><Icon name="play" />Pomodoro</h2>
        <div class="space-y-3">
          {#if pomodoro.current}
            {@const current = pomodoro.current}
            <div class="flex flex-wrap items-end justify-between gap-3">
              <div>
                <p
                  class={['font-semibold', current.phase === 'focus' ? 'text-accent' : 'text-warn']}
                >
                  {current.phase === 'focus' ? 'Focus' : 'Break'}
                  <span class="font-normal text-faint">· round {current.round}</span>
                </p>
                <p role="timer" class="readout text-5xl leading-tight font-semibold tabular-nums">
                  {formatClock(current.remainingMs)}
                  <span class="text-base font-normal text-faint">left</span>
                </p>
              </div>
              <button type="button" class="btn" onclick={() => pomodoro.end()}>
                <Icon name="stop" />Stop pomodoro
              </button>
            </div>
          {:else}
            <button type="button" class="btn" onclick={() => pomodoro.begin()}>
              <Icon name="play" />Start pomodoro
            </button>
          {/if}
          <fieldset class="flex flex-wrap items-end gap-x-4 gap-y-2" disabled={!!pomodoro.current}>
            <legend class="sr-only">Pomodoro settings</legend>
            <div class="space-y-1">
              <label for="pomodoro-focus" class="block text-sm font-medium">Focus, minutes</label>
              <input
                id="pomodoro-focus"
                type="number"
                class="field w-24"
                min={FOCUS_RANGE[0]}
                max={FOCUS_RANGE[1]}
                step="1"
                value={pomodoro.settings.focus}
                onchange={(event) => setMinutes('focus', event.currentTarget)}
              />
            </div>
            <div class="space-y-1">
              <label for="pomodoro-rest" class="block text-sm font-medium">Break, minutes</label>
              <input
                id="pomodoro-rest"
                type="number"
                class="field w-24"
                min={REST_RANGE[0]}
                max={REST_RANGE[1]}
                step="1"
                value={pomodoro.settings.rest}
                onchange={(event) => setMinutes('rest', event.currentTarget)}
              />
            </div>
            <label class="flex min-h-[2.15rem] items-center gap-2">
              <input
                type="checkbox"
                checked={pomodoro.settings.sound}
                onchange={(event) => pomodoro.change({ sound: event.currentTarget.checked })}
              />
              Sound at each change
            </label>
          </fieldset>
          <p class="text-sm text-faint">
            {pomodoro.current ? 'Stop the pomodoro to change it. ' : ''}It runs only in this browser
            and does not start or stop study sessions.
          </p>
        </div>
      </section>
    </div>

    <section aria-labelledby="overview" class="card widget" style:--i={2}>
      <h2 id="overview" class="eyebrow"><Icon name="calendar" />Overview</h2>
      <div class="space-y-4">
        <p>
          <span class="text-faint">Today</span>
          <span class="ml-1 text-2xl font-semibold tabular-nums">
            {formatMinutes(data.today_minutes)}
          </span>
        </p>

        <div>
          <h3 class="mb-1 text-sm font-semibold text-soft">
            Last 7 days
            <span class="font-normal text-faint">{formatMinutes(totalMinutes(data.week))}</span>
          </h3>
          {#if data.week.length > 0}
            <ul class="space-y-1 text-sm">
              {#each dayBars(data.week) as day (day.date)}
                <li class="grid grid-cols-[5.5rem_minmax(0,1fr)_4.5rem] items-center gap-x-2">
                  <span class={[day.date === clock.today && 'font-semibold']}>
                    {formatRelativeDay(day.date, clock.today)}
                  </span>
                  <span class="h-2.5 overflow-hidden rounded-full bg-sunken" aria-hidden="true">
                    <span class="block h-full bg-accent" style:width="{day.share}%"></span>
                  </span>
                  <span class="text-right text-soft tabular-nums">
                    <span class="sr-only">{weekdayName(day.date, 'long')}:</span>
                    {formatMinutes(day.minutes)}
                  </span>
                </li>
              {/each}
            </ul>
          {:else}
            <p class="text-sm text-faint">No days listed.</p>
          {/if}
        </div>

        <div>
          <h3 class="mb-1 text-sm font-semibold text-soft">
            Last 30 days by course
            <span class="font-normal text-faint">
              {formatMinutes(totalMinutes(data.by_course))}
            </span>
          </h3>
          {#if courseBars(data.by_course).length > 0}
            <ul class="space-y-1.5 text-sm">
              {#each courseBars(data.by_course) as row, i (i)}
                <li>
                  <div class="flex items-baseline gap-x-2">
                    <span class="min-w-0 flex-1 wrap-anywhere">
                      <CourseLink courseKey={row.course_key}>
                        {row.title?.trim() || row.course_key || 'No course'}
                      </CourseLink>
                    </span>
                    <span class="text-soft tabular-nums">{formatMinutes(row.minutes)}</span>
                  </div>
                  <span class="block h-2 overflow-hidden rounded-full bg-sunken" aria-hidden="true">
                    <span class="block h-full bg-accent" style:width="{row.share}%"></span>
                  </span>
                </li>
              {/each}
            </ul>
          {:else}
            <p class="text-sm text-faint">Nothing recorded in the last 30 days.</p>
          {/if}
        </div>
      </div>
    </section>
  </div>

  <section aria-labelledby="sessions" class="mt-6">
    <h2 id="sessions" tabindex="-1" class="section-label mb-2 outline-none">
      Sessions <span class="font-normal tracking-normal normal-case">latest 50</span>
    </h2>
    <div class="card">
      {#if data.sessions.length > 0}
        <ul class="grouped">
          {#each data.sessions as session (session.id)}
            <li class="grouped-row flex-wrap gap-y-1">
              <div class="min-w-0 flex-1 basis-56">
                <p class="font-medium wrap-anywhere">
                  <CourseLink courseKey={session.course_key}>{sessionTitle(session)}</CourseLink>
                </p>
                {#if session.note}<p class="text-sm wrap-anywhere text-soft">{session.note}</p>{/if}
                <p class="text-sm text-faint tabular-nums">{when(session)}</p>
              </div>
              <p class="text-sm font-semibold tabular-nums">
                {session.ended_at ? sessionLength(session) : 'Running'}
              </p>
              {#if session.ended_at}
                <button
                  type="button"
                  class="btn"
                  aria-haspopup="dialog"
                  onclick={() => askDelete(session)}
                >
                  <Icon name="trash" />Delete
                  <span class="sr-only">
                    the session “{sessionTitle(session)}”, {when(session)}
                  </span>
                </button>
              {/if}
            </li>
          {/each}
        </ul>
      {:else}
        <p class="px-4 py-3 text-soft">No study sessions yet.</p>
      {/if}
    </div>
  </section>
{:else if resource.pending || !resource.error}
  <div class="card"><Skeleton lines={8} label="Loading the study timer…" /></div>
{/if}

{#snippet deleteFooter()}
  <button type="button" class="btn btn-primary" disabled={deleteBusy} onclick={confirmDelete}>
    <Icon name="trash" />{deleteBusy ? 'Deleting…' : 'Delete'}
  </button>
  <button type="button" class="btn" onclick={closeDelete}>Cancel</button>
{/snippet}

<Dialog
  open={deleting !== null}
  title="Delete this study session?"
  onclose={closeDelete}
  footer={deleteFooter}
>
  {#if deleting}
    <div class="space-y-2">
      <p class="rounded-lg bg-sunken px-3 py-2">
        <span class="block font-medium wrap-anywhere">{sessionTitle(deleting)}</span>
        <span class="block text-sm text-soft tabular-nums">
          {when(deleting)} · {sessionLength(deleting)}
        </span>
      </p>
      <p>It is removed from JKU Hub for good and no longer counts in the overview.</p>
      {#if deleteError}<ErrorNotice title="Not deleted." message={deleteError} />{/if}
    </div>
  {/if}
</Dialog>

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
