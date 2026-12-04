<script lang="ts">
  import type { Grade } from '#lib/api/types.ts';
  import { formatEcts, gradeNotes, gradeText } from '#lib/grades.ts';
  import { clock } from '#lib/state/clock.svelte.ts';
  import { formatDay } from '#lib/time.ts';
  import CourseLink from './CourseLink.svelte';
  import Icon, { type IconName } from './Icon.svelte';

  interface Props {
    grade: Grade;
    /** Off on the course's own page. */
    linked?: boolean;
    /** Where the rows are not grouped by term. */
    showTerm?: boolean;
  }
  let { grade, linked = true, showTerm = false }: Props = $props();

  const NOTE_ICONS: Record<string, IconName> = { Negative: 'cross', Recognised: 'check' };
  const notes = $derived(gradeNotes(grade));
  const meta = $derived(
    [
      grade.course_type,
      grade.lva_nr && `LVA ${grade.lva_nr}`,
      showTerm && grade.term,
      grade.module && `Module: ${grade.module}`,
    ].filter(Boolean),
  );
</script>

<li
  class={[
    '@container py-2.5 pr-4',
    // A mark at the edge as well, so that it is seen while scanning the grades.
    grade.counts_for_average
      ? 'pl-4'
      : 'border-l-4 border-l-line-strong pl-3 [border-left-style:dashed]',
  ]}
>
  <!-- The grade is next to the title in a wide card, below it in a narrow one. -->
  <div class="grid gap-x-4 @sm:grid-cols-[minmax(0,1fr)_auto] @sm:grid-rows-[auto_1fr]">
    <p class="font-medium wrap-anywhere">
      <CourseLink courseKey={linked ? grade.course_key : null}>{grade.title}</CourseLink>
    </p>
    <div
      class="flex flex-wrap items-baseline gap-x-3 @sm:col-start-2 @sm:row-span-2 @sm:row-start-1 @sm:block @sm:max-w-44 @sm:text-right"
    >
      <p class={['font-semibold wrap-anywhere', !grade.positive && 'text-bad']}>
        <span class="sr-only">Grade:</span>
        {gradeText(grade)}
      </p>
      <p class="text-sm text-faint tabular-nums">{formatEcts(grade.ects)}</p>
      <p class="text-sm whitespace-nowrap text-faint">{formatDay(grade.graded_on, clock.today)}</p>
    </div>
    <div class="min-w-0 @sm:col-start-1">
      {#if meta.length > 0}
        <p class="text-sm wrap-anywhere text-faint">{meta.join(' · ')}</p>
      {/if}
      {#if notes.length > 0}
        <p class="flex flex-wrap gap-x-3 text-xs font-semibold">
          {#each notes as note (note)}
            <span
              class={[
                'inline-flex items-center gap-1',
                note === 'Negative' ? 'text-bad' : 'text-soft',
              ]}
            >
              <Icon name={NOTE_ICONS[note] ?? 'minus'} />{note}
            </span>
          {/each}
        </p>
      {/if}
    </div>
  </div>
</li>
