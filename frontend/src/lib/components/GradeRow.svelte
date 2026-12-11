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

<li class="grouped-row @container items-start [--row-inset:2.5rem]">
  <!-- A leading mark as well, so that it is seen while scanning the grades: filled when the grade
       counts for the average, a dashed ring when it does not. -->
  <span
    class={[
      'mt-[0.4375rem] size-2.5 shrink-0 rounded-full',
      grade.counts_for_average
        ? grade.positive
          ? 'bg-accent'
          : 'bg-bad'
        : 'border-[1.5px] border-dashed border-line-strong',
    ]}
    aria-hidden="true"
  ></span>
  <!-- The grade is next to the title in a wide card, below it in a narrow one. -->
  <div
    class="grid min-w-0 flex-1 gap-x-4 @sm:grid-cols-[minmax(0,1fr)_auto] @sm:grid-rows-[auto_1fr]"
  >
    <p class="text-base font-medium wrap-anywhere">
      <CourseLink courseKey={linked ? grade.course_key : null}>{grade.title}</CourseLink>
    </p>
    <div
      class="flex flex-wrap items-baseline gap-x-3 @sm:col-start-2 @sm:row-span-2 @sm:row-start-1 @sm:block @sm:max-w-44 @sm:text-right"
    >
      <p class={['text-[1.0625rem] font-semibold wrap-anywhere', !grade.positive && 'text-bad']}>
        <span class="sr-only">Grade:</span>
        {gradeText(grade)}
      </p>
      <p class="text-sm text-soft tabular-nums">{formatEcts(grade.ects)}</p>
      <p class="text-sm whitespace-nowrap text-soft">{formatDay(grade.graded_on, clock.today)}</p>
    </div>
    <div class="min-w-0 @sm:col-start-1">
      {#if meta.length > 0}
        <p class="text-sm wrap-anywhere text-soft">{meta.join(' · ')}</p>
      {/if}
      {#if notes.length > 0}
        <p class="mt-1 flex flex-wrap gap-1.5 text-xs font-semibold">
          {#each notes as note (note)}
            <span
              class={[
                'inline-flex items-center gap-1 rounded-lg px-[0.4375rem] leading-5',
                note === 'Negative' ? 'bg-bad-wash text-bad' : 'bg-sunken text-soft',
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
