<script lang="ts">
  import { onMount, tick, untrack } from 'svelte';
  import { SvelteSet } from 'svelte/reactivity';
  import type { DownloadJob, MoodleFiles } from '#lib/api/types.ts';
  import {
    busyElsewhere,
    canDownload,
    collapse,
    FILES_SHOWN,
    filesSummary,
    formatSize,
    isRunning,
    jobCounts,
    jobSummary,
    jobTitle,
    localPath,
    PROBLEMS_SHOWN,
    visibleText,
  } from '#lib/files.ts';
  import { clock } from '#lib/state/clock.svelte.ts';
  import { CourseFiles } from '#lib/state/course-files.svelte.ts';
  import { offline } from '#lib/state/offline.svelte.ts';
  import { formatDateTime, formatTime, sentence } from '#lib/time.ts';
  import CourseLink from './CourseLink.svelte';
  import DownloadDialog from './DownloadDialog.svelte';
  import ErrorNotice from './ErrorNotice.svelte';
  import Icon, { type IconName } from './Icon.svelte';

  interface Props {
    /** The course; the page creates this anew for another course. */
    courseKey: string;
  }
  let { courseKey }: Props = $props();

  const files = new CourseFiles(untrack(() => courseKey));
  const resource = files.resource;
  const data = $derived(resource.data);
  const courses = $derived(data?.courses ?? []);
  const job = $derived(data?.job ?? null);
  const running = $derived(isRunning(job));
  const elsewhere = $derived(busyElsewhere(data, files.key));
  const stopSent = $derived(running && job !== null && files.stopSentFor === job.id);

  let confirming = $state(false);
  let again = $state(false);
  let progressHeading = $state<HTMLElement | null>(null);
  const expanded = new SvelteSet<number>();
  let problemsExpanded = $state(false);
  let copyNote = $state<{ id: number; ok: boolean; text: string } | null>(null);

  const blocked = $derived(
    running
      ? 'A download of this course is running.'
      : elsewhere
        ? 'A download for another course is running. Wait until it has finished.'
        : courses.length === 0
          ? 'JKU Hub knows no Moodle course for this course.'
          : null,
  );

  function ask(): void {
    files.clearStartError();
    again = false;
    confirming = true;
  }

  function closeConfirm(): void {
    if (!files.starting) confirming = false;
  }

  async function download(withOld: boolean): Promise<void> {
    if (!canDownload(data, files.key)) return;
    if (!(await files.download(withOld))) return;
    confirming = false;
    await tick();
    progressHeading?.focus();
  }

  async function copy(course: MoodleFiles): Promise<void> {
    const id = course.moodle_course_id;
    copyNote = null;
    try {
      // Not there without a secure context (plain HTTP from another device).
      await navigator.clipboard.writeText(course.folder);
      copyNote = { id, ok: true, text: 'Copied.' };
    } catch {
      const field = document.getElementById(`folder-${id}`);
      if (field) window.getSelection()?.selectAllChildren(field);
      copyNote = {
        id,
        ok: false,
        text: 'Could not copy here. The path is selected: press Ctrl+C.',
      };
    }
  }

  function toggle(id: number): void {
    if (expanded.has(id)) expanded.delete(id);
    else expanded.add(id);
  }

  const STATE_ICON: Record<DownloadJob['state'], IconName> = {
    running: 'sync',
    done: 'check',
    stopped: 'stop',
    failed: 'alert',
  };

  onMount(() => files.start());
</script>

<p role="status" class="sr-only">{files.announcement}</p>

{#snippet problems(list: readonly string[])}
  {@const { shown, hidden } = collapse(list, PROBLEMS_SHOWN, problemsExpanded)}
  {#if list.length > 0}
    <div>
      <h4 class="text-sm font-semibold">
        Problems <span class="font-normal text-faint">{list.length}</span>
      </h4>
      <ul id="file-problems" class="mt-1 list-disc space-y-0.5 pl-5 text-sm">
        {#each shown as problem, i (i)}
          <li class="wrap-anywhere">{visibleText(problem)}</li>
        {/each}
      </ul>
      {#if hidden > 0 || problemsExpanded}
        <button
          type="button"
          class="link mt-1 text-sm"
          aria-expanded={problemsExpanded}
          aria-controls="file-problems"
          onclick={() => (problemsExpanded = !problemsExpanded)}
        >
          {problemsExpanded ? 'Show fewer' : `Show all ${list.length} problems`}
        </button>
      {/if}
    </div>
  {/if}
{/snippet}

{#if data && courses.length > 0}
  <section aria-labelledby="files">
    <div class="mb-1.5 flex flex-wrap items-baseline gap-x-3">
      <h2 id="files" class="font-semibold">Files</h2>
      <span class="ml-auto text-sm text-faint">From Moodle, on this computer</span>
    </div>
    <div class="card divide-y divide-line" aria-busy={resource.pending}>
      {#if resource.error}
        <div class="px-4 py-3">
          <ErrorNotice
            title="Could not refresh."
            message={resource.error}
            note={resource.loadedAt ? `Showing files as of ${formatTime(resource.loadedAt)}.` : ''}
            onretry={() => void files.refresh()}
            busy={resource.pending}
          />
        </div>
      {/if}

      <div class="space-y-3 px-4 py-3">
        {#if job && running}
          <div class="flex flex-wrap items-center gap-x-3 gap-y-2">
            <h3
              bind:this={progressHeading}
              tabindex="-1"
              class="flex min-w-0 flex-1 items-center gap-1.5 font-semibold outline-none"
            >
              <span class="text-accent"><Icon name="sync" spin /></span>
              {stopSent ? 'Stopping after the current file…' : jobTitle(job)}
            </h3>
            <button
              type="button"
              class="btn"
              disabled={files.stopping || stopSent}
              onclick={() => void files.stop()}
            >
              <Icon name="stop" />{files.stopping ? 'Stopping…' : 'Stop'}
            </button>
          </div>
          <dl class="grid grid-cols-3 gap-2">
            {#each jobCounts(job) as count (count.label)}
              <div class="min-w-0 rounded-lg bg-sunken px-2.5 py-1.5">
                <dt class="truncate text-xs text-soft">{count.label}</dt>
                <dd class="text-lg font-semibold tabular-nums">{count.value}</dd>
              </div>
            {/each}
          </dl>
          <p class="text-sm wrap-anywhere">
            <span class="text-faint">Now:</span>
            {job.current === null ? 'Starting…' : visibleText(job.current)}
          </p>
          <p class="text-sm text-soft">
            Started at {formatTime(job.started_at)}. Each page opened counts as viewed in Moodle.
          </p>
          {#if files.stopError}
            <ErrorNotice
              title={files.stopError.title}
              message={files.stopError.message}
              note={files.stopError.note}
            />
          {/if}
          {@render problems(job.problems)}
        {:else}
          {#if job}
            <div
              class={[
                'space-y-1 rounded-lg border px-3 py-2 text-sm',
                job.state === 'done' && 'border-line bg-accent-wash',
                job.state === 'stopped' && 'border-line bg-warn-wash',
                job.state === 'failed' && 'border-bad bg-bad-wash',
              ]}
            >
              <h3 class="flex flex-wrap items-center gap-x-1.5 font-semibold">
                <span
                  class={[
                    job.state === 'done' && 'text-accent',
                    job.state === 'stopped' && 'text-warn',
                    job.state === 'failed' && 'text-bad',
                  ]}
                >
                  <Icon name={STATE_ICON[job.state]} />
                </span>
                {jobTitle(job)}
                {#if job.finished_at}
                  <span class="font-normal text-soft tabular-nums">
                    {formatDateTime(job.finished_at, clock.today)}
                  </span>
                {/if}
              </h3>
              {#if job.error}
                <p class="font-medium wrap-anywhere">{sentence(visibleText(job.error))}</p>
              {/if}
              <p>{jobSummary(job)}</p>
            </div>
            {@render problems(job.problems)}
          {/if}

          <div class="space-y-1.5">
            <button
              type="button"
              class="btn"
              aria-haspopup="dialog"
              aria-describedby="files-note"
              disabled={!canDownload(data, files.key)}
              onclick={ask}
            >
              <Icon name="download" />Download files from Moodle…
            </button>
            {#if elsewhere}
              <p class="flex gap-2 text-sm">
                <span class="pt-0.5 text-warn"><Icon name="info" /></span>
                <span>
                  A download for
                  <CourseLink courseKey={data.busy_with}>another course</CourseLink>
                  is running. This one can start when it has finished.
                </span>
              </p>
            {/if}
            <p id="files-note" class="text-sm text-soft">
              Opens each file and folder of this course in Moodle, which marks it as viewed. Asks
              first.
            </p>
          </div>
        {/if}
      </div>

      {#each courses as course (course.moodle_course_id)}
        {@const id = course.moodle_course_id}
        {@const list = collapse(course.files, FILES_SHOWN, expanded.has(id))}
        <section class="space-y-2 px-4 py-3" aria-labelledby="files-course-{id}">
          <h3 id="files-course-{id}" class="text-sm font-semibold wrap-anywhere text-soft">
            {visibleText(course.name)}
          </h3>
          <div class="space-y-1">
            <p class="text-sm text-faint">Folder on this computer</p>
            <div class="flex flex-wrap items-start gap-2">
              <code
                id="folder-{id}"
                class="min-w-0 flex-1 basis-56 rounded bg-sunken px-2 py-1.5 font-mono text-[0.8rem] wrap-anywhere select-all"
              >
                {visibleText(course.folder)}
              </code>
              <button type="button" class="btn" onclick={() => void copy(course)}>
                <Icon name="copy" />Copy<span class="sr-only"> the folder path</span>
              </button>
            </div>
            <p role="status" class="text-sm">
              {#if copyNote?.id === id}
                <span class={copyNote.ok ? 'text-accent' : 'text-warn'}>{copyNote.text}</span>
              {/if}
            </p>
          </div>
          <p class="text-sm">{filesSummary(course)}</p>
          {#if course.files.length > 0}
            <ul id="files-list-{id}" class="divide-y divide-line border-y border-line">
              {#each list.shown as file, i (i)}
                <li class="py-1.5">
                  <span class={['block wrap-anywhere', !file.on_disk && 'text-soft']}>
                    {visibleText(localPath(file.path, course.folder))}
                  </span>
                  <span class="flex flex-wrap gap-x-2 text-sm text-faint tabular-nums">
                    <span>{formatSize(file.size)}</span>
                    <span>{formatDateTime(file.downloaded_at, clock.today)}</span>
                    {#if !file.on_disk}
                      <span class="inline-flex items-center gap-1 font-semibold text-warn">
                        <Icon name="alert" />No longer on this computer
                      </span>
                    {/if}
                  </span>
                </li>
              {/each}
            </ul>
            {#if list.hidden > 0 || expanded.has(id)}
              <button
                type="button"
                class="link text-sm"
                aria-expanded={expanded.has(id)}
                aria-controls="files-list-{id}"
                onclick={() => toggle(id)}
              >
                {expanded.has(id) ? 'Show fewer' : `Show all ${course.files.length} files`}
              </button>
            {/if}
          {/if}
        </section>
      {/each}
    </div>
  </section>
{:else if !data && resource.error && resource.errorStatus !== 404}
  <section aria-labelledby="files">
    <h2 id="files" class="mb-1.5 font-semibold">Files</h2>
    <ErrorNotice
      title="Could not load the downloaded files."
      message={resource.error}
      note={offline.active ? 'Files are never kept for offline reading.' : ''}
      onretry={() => void files.refresh()}
      busy={resource.pending}
    />
  </section>
{/if}

<DownloadDialog
  open={confirming}
  folders={courses.map((course) => course.folder)}
  starting={files.starting}
  error={files.startError}
  {blocked}
  bind:again
  ondownload={(withOld: boolean) => void download(withOld)}
  onclose={closeConfirm}
/>
