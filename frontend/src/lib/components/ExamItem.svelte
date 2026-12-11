<script lang="ts">
  import type { Exam } from '#lib/api/types.ts';
  import {
    examMeta,
    examTime,
    isOver,
    registrationOf,
    registrationWindow,
    seatsOf,
    unregisterNote,
    type RegistrationLevel,
  } from '#lib/exams.ts';
  import { clock } from '#lib/state/clock.svelte.ts';
  import { formatDistance } from '#lib/time.ts';
  import CourseLink from './CourseLink.svelte';
  import Icon, { type IconName } from './Icon.svelte';
  import OldNew from './OldNew.svelte';
  import RoomLine from './RoomLine.svelte';
  import StatusBadge from './StatusBadge.svelte';

  interface Props {
    exam: Exam;
    /** Opens the confirmation. Past and cancelled exams do not offer it. */
    onregister: (exam: Exam) => void;
    /** Off on the course's own page. */
    linked?: boolean;
  }
  let { exam, onregister, linked = true }: Props = $props();

  const ICONS: Record<RegistrationLevel, IconName> = {
    yes: 'check',
    no: 'circle',
    unknown: 'unknown',
  };
  const COLORS: Record<RegistrationLevel, string> = {
    yes: 'bg-accent-wash text-accent',
    no: 'bg-sunken text-ink',
    unknown: 'bg-warn-wash text-warn',
  };

  const cancelled = $derived(exam.status === 'cancelled');
  const over = $derived(isOver(exam, clock.minute));
  const meta = $derived(examMeta(exam));
  const registration = $derived(registrationOf(exam));
  const period = $derived(registrationWindow(exam, clock.minute, clock.today));
  const unregister = $derived(unregisterNote(exam, clock.minute, clock.today));
  const seats = $derived(seatsOf(exam));
</script>

<li class={['grouped-row @container items-start [--row-inset:3.75rem]', cancelled && 'hatched']}>
  <span
    class="mt-0.5 flex size-8 shrink-0 items-center justify-center rounded-full bg-accent-wash text-accent"
    aria-hidden="true"
  >
    <Icon name="calendar" />
  </span>
  <div class="grid min-w-0 flex-1 gap-x-6 gap-y-2 @2xl:grid-cols-[minmax(0,1fr)_17rem]">
    <div class="min-w-0 space-y-0.5">
      <p class="flex flex-wrap items-baseline gap-x-3 tabular-nums">
        <span class={['font-semibold', cancelled && 'text-soft line-through']}>
          {examTime(exam, clock.today)}
        </span>
        {#if !over && !cancelled}
          <span class="text-sm text-soft">{formatDistance(exam.start, clock.minute)}</span>
        {/if}
        <StatusBadge event={exam} />
      </p>
      <h3 class={['text-base font-medium wrap-anywhere', cancelled && 'text-soft line-through']}>
        <CourseLink courseKey={linked ? exam.course_key : null}>{exam.title}</CourseLink>
      </h3>
      {#if meta}<p class="text-sm wrap-anywhere text-soft">{meta}</p>{/if}
      {#if cancelled}
        <p class="text-sm text-soft">JKU no longer lists this exam.</p>
      {/if}
      <RoomLine event={exam} />
      {#if exam.change && (exam.status === 'moved' || exam.status === 'room_changed')}
        <OldNew change={exam.change} />
      {/if}
    </div>
    <div class="min-w-0 space-y-1 text-sm text-soft">
      <p>
        <span
          class={[
            'inline-flex items-center gap-1 rounded-lg px-[0.4375rem] text-xs leading-5 font-semibold wrap-anywhere',
            COLORS[registration.level],
          ]}
        >
          <Icon name={ICONS[registration.level]} />
          {registration.text}
        </span>
      </p>
      {#if !over && !cancelled}
        <p class={[period.urgent && 'font-semibold text-warn']}>
          {#if period.urgent}<Icon name="clock" />{/if}
          {period.text}
        </p>
        {#if unregister}<p>{unregister}</p>{/if}
        <p class={['tabular-nums', seats.full && 'font-semibold text-warn']}>{seats.text}</p>
        <p class="pt-1">
          <button type="button" class="btn" aria-haspopup="dialog" onclick={() => onregister(exam)}>
            Register or unregister…<span class="sr-only"> {exam.title}</span>
          </button>
        </p>
      {/if}
    </div>
  </div>
</li>
