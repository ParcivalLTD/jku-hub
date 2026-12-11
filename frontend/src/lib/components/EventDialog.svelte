<script lang="ts">
  import type { HubEvent } from '#lib/api/types.ts';
  import { eventMeta } from '#lib/events.ts';
  import { clock } from '#lib/state/clock.svelte.ts';
  import { formatDateTime, formatRange } from '#lib/time.ts';
  import CourseLink from './CourseLink.svelte';
  import Dialog from './Dialog.svelte';
  import OldNew from './OldNew.svelte';
  import RoomLine from './RoomLine.svelte';
  import StatusBadge from './StatusBadge.svelte';

  interface Props {
    event: HubEvent | null;
    onclose: () => void;
  }
  let { event, onclose }: Props = $props();
</script>

{#snippet heading()}
  <CourseLink courseKey={event?.course_key}>{event?.title ?? ''}</CourseLink>
{/snippet}

<Dialog open={event !== null} title={event?.title ?? ''} {heading} {onclose}>
  {#if event}
    {@const meta = eventMeta(event)}
    <div class="space-y-2">
      <StatusBadge {event} />
      <p
        class={[
          'text-[1.0625rem] font-medium tabular-nums',
          event.status === 'cancelled' && 'line-through',
        ]}
      >
        {formatRange(event.start, event.end, clock.today)}
      </p>
      {#if meta}<p class="text-sm wrap-anywhere text-soft">{meta}</p>{/if}
      <RoomLine {event} />
      {#if event.status === 'cancelled'}
        <p class="text-sm text-soft">
          No longer in KUSSS. It may have been cancelled, removed, or replaced by another event.
        </p>
      {/if}
      {#if event.change}
        {#if event.change.kind === 'moved' || event.change.kind === 'room_changed'}
          <OldNew change={event.change} />
        {/if}
        <p class="text-sm text-faint">
          Noticed {formatDateTime(event.change.detected_at, clock.today)}
        </p>
      {/if}
    </div>
  {/if}
</Dialog>
