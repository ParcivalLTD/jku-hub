<script lang="ts">
  import type { Deadline } from '#lib/api/types.ts';
  import { isOverdue, moduleLabel, moodleNote } from '#lib/deadlines.ts';
  import { clock } from '#lib/state/clock.svelte.ts';
  import type { DeadlineActions } from '#lib/state/deadline-actions.svelte.ts';
  import { formatDateTime, formatDistance, HOUR, toMs } from '#lib/time.ts';
  import CourseLink from './CourseLink.svelte';
  import ExternalLink from './ExternalLink.svelte';
  import Icon from './Icon.svelte';

  interface Props {
    deadline: Deadline;
    actions: DeadlineActions;
    /** Off on the course's own page. */
    showCourse?: boolean;
  }
  let { deadline, actions, showCourse = true }: Props = $props();

  const overdue = $derived(isOverdue(deadline, clock.minute));
  const left = $derived(toMs(deadline.due) - clock.minute);
  const soon = $derived(!overdue && !deadline.done && left >= 0 && left < 24 * HOUR);
  const note = $derived(moodleNote(deadline));
  const lvas = $derived(deadline.lva_nrs.join(', '));
  const course = $derived(deadline.course_name ?? (deadline.course_key ? 'Course page' : null));
</script>

<li class="grouped-row @container [--row-inset:3.125rem]" aria-busy={actions.isSaving(deadline.id)}>
  <!-- One column of text in a narrow card, the due date in its own column in a wide one. -->
  <div
    class="grid min-w-0 flex-1 grid-cols-[1.25rem_minmax(0,1fr)_auto] gap-x-3.5 gap-y-1 @xl:grid-cols-[1.25rem_minmax(0,1fr)_13rem_auto]"
  >
    <!-- Larger than the box itself, so it is easy to hit on a phone. -->
    <label class="-m-2 flex items-start justify-center p-2 pt-[0.6rem]">
      <span class="sr-only">Done: {deadline.title}</span>
      <input
        type="checkbox"
        class="size-[1.15rem]"
        checked={deadline.done}
        onchange={(event) => actions.patch(deadline, { done: event.currentTarget.checked })}
      />
    </label>
    <div class="min-w-0">
      <p class="text-base font-medium wrap-anywhere text-ink">
        <ExternalLink
          url={deadline.url}
          hint="opens Moodle in a new tab"
          class={[deadline.done && 'line-through']}
        >
          {deadline.title}
        </ExternalLink>
        {#if deadline.done}<span class="capsule bg-sunken text-soft">Done</span>{/if}
        {#if deadline.hidden}<span class="capsule bg-sunken text-soft">Hidden</span>{/if}
      </p>
      <p class="text-sm wrap-anywhere text-soft">
        {moduleLabel(deadline.module)}
        {#if showCourse && course}
          · <CourseLink courseKey={deadline.course_key}>{course}</CourseLink>
        {/if}
        {#if lvas}· {lvas}{/if}
      </p>
      {#if note}<p class="text-sm text-soft">{note}</p>{/if}
    </div>
    <p
      class="col-start-2 row-start-2 flex flex-wrap items-center gap-x-2 gap-y-1 text-sm tabular-nums @xl:col-start-3 @xl:row-start-1 @xl:flex-col @xl:items-end @xl:pt-0.5 @xl:text-right"
    >
      <span class="text-soft">{formatDateTime(deadline.due, clock.today)}</span>
      <span
        class={[
          'inline-flex items-center gap-1',
          overdue && 'capsule bg-bad-wash text-bad',
          soon && 'capsule bg-warn-wash text-warn',
          !overdue && !soon && 'text-soft',
        ]}
      >
        {#if overdue}<Icon name="alert" />Overdue,{:else if soon}<Icon name="clock" />{/if}
        {formatDistance(deadline.due, clock.minute)}
      </span>
    </p>
    <button
      type="button"
      class="btn btn-quiet col-start-3 row-start-1 -my-1 -mr-2 min-w-16 self-start px-2 text-sm @xl:col-start-4"
      onclick={() => actions.patch(deadline, { hidden: !deadline.hidden })}
    >
      {deadline.hidden ? 'Unhide' : 'Hide'}<span class="sr-only"> {deadline.title}</span>
    </button>
  </div>
</li>

<style>
  /* A small status capsule, as everywhere in the redesign. */
  .capsule {
    display: inline-flex;
    align-items: center;
    gap: 0.25rem;
    padding: 0.0625rem 0.4375rem;
    border-radius: 8px;
    font-size: 0.75rem;
    line-height: 1.25rem;
    font-weight: 600;
    vertical-align: 0.0625rem;
  }
</style>
