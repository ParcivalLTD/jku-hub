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

<li class="@container" aria-busy={actions.isSaving(deadline.id)}>
  <!-- One column of text in a narrow card, the due date in its own column in a wide one. -->
  <div
    class="grid grid-cols-[1.25rem_minmax(0,1fr)_auto] gap-x-3 gap-y-0.5 px-4 py-2 @xl:grid-cols-[1.25rem_minmax(0,1fr)_14rem_auto]"
  >
    <!-- Larger than the box itself, so it is easy to hit on a phone. -->
    <label class="-m-2 flex items-start justify-center p-2 pt-[0.65rem]">
      <span class="sr-only">Done: {deadline.title}</span>
      <input
        type="checkbox"
        class="size-[1.1rem]"
        checked={deadline.done}
        onchange={(event) => actions.patch(deadline, { done: event.currentTarget.checked })}
      />
    </label>
    <div class="min-w-0">
      <p class="font-medium wrap-anywhere">
        <ExternalLink
          url={deadline.url}
          hint="opens Moodle in a new tab"
          class={[deadline.done && 'line-through']}
        >
          {deadline.title}
        </ExternalLink>
        {#if deadline.done}<span class="text-xs font-normal text-faint">Done</span>{/if}
        {#if deadline.hidden}<span class="text-xs font-normal text-faint">Hidden</span>{/if}
      </p>
      <p class="text-sm wrap-anywhere text-faint">
        {moduleLabel(deadline.module)}
        {#if showCourse && course}
          · <CourseLink courseKey={deadline.course_key}>{course}</CourseLink>
        {/if}
        {#if lvas}· {lvas}{/if}
      </p>
      {#if note}<p class="text-sm text-faint">{note}</p>{/if}
    </div>
    <p
      class="col-start-2 row-start-2 flex flex-wrap items-center gap-x-2 text-sm tabular-nums @xl:col-start-3 @xl:row-start-1 @xl:flex-col @xl:items-start"
    >
      <span class="text-soft">{formatDateTime(deadline.due, clock.today)}</span>
      <span
        class={[
          'inline-flex items-center gap-1',
          overdue && 'font-semibold text-bad',
          soon && 'font-semibold text-warn',
          !overdue && !soon && 'text-faint',
        ]}
      >
        {#if overdue}<Icon name="alert" />Overdue,{:else if soon}<Icon name="clock" />{/if}
        {formatDistance(deadline.due, clock.minute)}
      </span>
    </p>
    <button
      type="button"
      class="btn btn-quiet col-start-3 row-start-1 -mt-1 -mr-2 min-w-16 self-start px-2 text-sm @xl:col-start-4"
      onclick={() => actions.patch(deadline, { hidden: !deadline.hidden })}
    >
      {deadline.hidden ? 'Unhide' : 'Hide'}<span class="sr-only"> {deadline.title}</span>
    </button>
  </div>
</li>
