<script lang="ts">
  import type { HubEvent } from '#lib/api/types.ts';
  import { phaseOf } from '#lib/countdown.ts';
  import { eventMeta } from '#lib/events.ts';
  import { clock } from '#lib/state/clock.svelte.ts';
  import { DAY, formatDateTime, formatTime, toMs } from '#lib/time.ts';
  import { isAllDay } from '#lib/weekLayout.ts';
  import CourseLink from './CourseLink.svelte';
  import OldNew from './OldNew.svelte';
  import RoomLine from './RoomLine.svelte';
  import StatusBadge from './StatusBadge.svelte';

  interface Props {
    event: HubEvent;
  }
  let { event }: Props = $props();

  const allDay = $derived(isAllDay(event));
  const cancelled = $derived(event.status === 'cancelled');
  const phase = $derived(phaseOf(event.start, event.end, clock.minute));
  const meta = $derived(eventMeta(event));
  const lastsDays = $derived(toMs(event.end) - toMs(event.start) >= DAY);
</script>

<li
  class={[
    'grouped-row items-start [--row-inset:5.5rem]',
    cancelled && 'hatched',
    phase === 'running' && !cancelled && 'bg-accent-wash',
  ]}
>
  <div class="w-[3.625rem] shrink-0 pt-px text-sm leading-5 tabular-nums">
    <p class={[cancelled && 'line-through', phase === 'over' ? 'text-soft' : 'font-semibold']}>
      {allDay ? 'All day' : formatTime(event.start)}
    </p>
    {#if !allDay && event.end !== event.start}
      <p class={['text-soft', cancelled && 'line-through']}>
        <span class="sr-only">to</span>
        {lastsDays ? formatDateTime(event.end, clock.today) : formatTime(event.end)}
      </p>
    {/if}
  </div>
  <div class="min-w-0 flex-1 space-y-0.5">
    <div class="flex flex-wrap items-center gap-x-2.5 gap-y-0.5">
      <h3
        class={[
          'text-base font-medium wrap-anywhere',
          cancelled && 'text-soft line-through',
          phase === 'over' && 'text-soft',
        ]}
      >
        <CourseLink courseKey={event.course_key}>{event.title}</CourseLink>
      </h3>
      <StatusBadge {event} />
      {#if phase === 'running' && !cancelled}
        <span
          class="rounded-lg bg-accent-wash px-[0.4375rem] text-xs leading-5 font-semibold text-accent"
        >
          Now
        </span>
      {:else if phase === 'over'}
        <span class="text-xs text-soft">Over</span>
      {/if}
    </div>
    {#if meta}<p class="text-sm wrap-anywhere text-soft">{meta}</p>{/if}
    {#if cancelled}
      <p class="text-sm text-soft">No longer in KUSSS.</p>
    {/if}
    <RoomLine {event} />
    {#if event.change && (event.status === 'moved' || event.status === 'room_changed')}
      <OldNew change={event.change} />
    {/if}
  </div>
</li>
