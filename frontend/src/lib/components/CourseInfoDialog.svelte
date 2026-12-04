<script lang="ts">
  import { untrack } from 'svelte';
  import { api } from '#lib/api/client.ts';
  import type { CourseInfo, PlanCourse } from '#lib/api/types.ts';
  import { externalUrl } from '#lib/links.ts';
  import { courseLabel, NOT_CHECKED } from '#lib/planner.ts';
  import { clock } from '#lib/state/clock.svelte.ts';
  import { Resource } from '#lib/state/resource.svelte.ts';
  import { formatDateTime } from '#lib/time.ts';
  import Dialog from './Dialog.svelte';
  import ErrorNotice from './ErrorNotice.svelte';
  import Icon from './Icon.svelte';
  import Skeleton from './Skeleton.svelte';

  interface Props {
    /** A course with a Studienhandbuch page, or null when the panel is closed. */
    course: PlanCourse | null;
    onclose: () => void;
  }
  let { course, onclose }: Props = $props();

  const info = new Resource<CourseInfo>();
  const pageId = $derived(course?.page_id ?? null);

  function load(): void {
    const id = pageId;
    if (id === null || !Number.isSafeInteger(id)) return;
    void info.load((signal) => api.courseInfo(id, signal));
  }

  $effect(() => {
    void pageId;
    untrack(() => {
      // Never show one course's details under another course's name.
      info.reset();
      load();
    });
  });
  $effect(() => () => info.cancel());
</script>

{#snippet footer()}
  {@const href = externalUrl(info.data?.url)}
  {#if href}
    <!-- eslint-disable-next-line svelte/no-navigation-without-resolve -- leaves the app -->
    <a {href} class="btn" target="_blank" rel="noopener noreferrer">
      Open in the Studienhandbuch <Icon name="external" />
      <span class="sr-only">(opens in a new tab)</span>
    </a>
  {/if}
  <button type="button" class="btn" onclick={onclose}>Close</button>
{/snippet}

<Dialog open={course !== null} title={course ? courseLabel(course) : ''} {onclose} {footer}>
  {#if info.error}
    <ErrorNotice
      title="Could not read the course details."
      message={info.error}
      onretry={load}
      busy={info.pending}
    />
  {:else if info.data}
    {@const data = info.data}
    <div class="space-y-3">
      <p class="text-sm text-faint">
        {[data.code, `Read ${formatDateTime(data.fetched_at, clock.today)}`]
          .filter(Boolean)
          .join(' · ')}
      </p>
      {#if data.fields.length > 0}
        <dl class="space-y-2">
          {#each data.fields as field, i (i)}
            <div>
              <dt class="text-sm font-semibold text-soft">{field.label}</dt>
              <dd class="whitespace-pre-line wrap-anywhere">{field.text}</dd>
            </div>
          {/each}
        </dl>
      {/if}
      <section class="rounded-lg border border-line px-3 py-2" aria-labelledby="prerequisites">
        <h3 id="prerequisites" class="flex flex-wrap items-baseline gap-x-2 text-sm font-semibold">
          Prerequisites
          <span class="inline-flex items-center gap-1 text-xs font-semibold text-warn">
            <Icon name="alert" />{NOT_CHECKED}
          </span>
        </h3>
        {#if data.prerequisites}
          <p class="mt-1 whitespace-pre-line wrap-anywhere">{data.prerequisites}</p>
        {:else}
          <p class="mt-1 text-soft">The Studienhandbuch gives none.</p>
        {/if}
        <p class="mt-1 text-sm text-faint">
          Shown as the Studienhandbuch words it. JKU Hub does not check whether you meet them.
        </p>
      </section>
    </div>
  {:else}
    <Skeleton lines={5} label="Reading the course details…" />
    <p class="px-4 text-sm text-faint">
      The first time, JKU Hub reads this page from the public Studienhandbuch and keeps it for 90
      days.
    </p>
  {/if}
</Dialog>
