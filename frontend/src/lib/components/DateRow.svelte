<script lang="ts">
  import type { CourseSummary, HubEvent } from '#lib/api/types.ts';
  import { clock } from '#lib/state/clock.svelte.ts';
  import { dateKey, formatDay, formatRange } from '#lib/time.ts';
  import { isAllDay } from '#lib/weekLayout.ts';
  import OldNew from './OldNew.svelte';
  import RoomLine from './RoomLine.svelte';
  import StatusBadge from './StatusBadge.svelte';

  interface Props {
    event: HubEvent;
    /** Only what differs from the course is worth repeating. */
    course: Pick<CourseSummary, 'title' | 'lecturers'>;
  }
  let { event, course }: Props = $props();

  const cancelled = $derived(event.status === 'cancelled');
  const extra = $derived(
    [
      event.kind === 'exam' && 'Prüfung',
      event.title !== course.title && event.title,
      event.lecturer && !course.lecturers.includes(event.lecturer) && event.lecturer,
    ].filter(Boolean),
  );
</script>

<li class={['px-4 py-2', cancelled && 'hatched']}>
  <div class="flex flex-wrap items-baseline gap-x-4">
    <p class={['tabular-nums sm:w-56', cancelled && 'text-soft line-through']}>
      {isAllDay(event)
        ? `${formatDay(dateKey(event.start), clock.today)}, all day`
        : formatRange(event.start, event.end, clock.today)}
    </p>
    <RoomLine {event} />
    <StatusBadge {event} />
  </div>
  {#if extra.length > 0}
    <p class="text-sm wrap-anywhere text-faint">{extra.join(' · ')}</p>
  {/if}
  {#if event.change && (event.status === 'moved' || event.status === 'room_changed')}
    <OldNew change={event.change} />
  {/if}
</li>
