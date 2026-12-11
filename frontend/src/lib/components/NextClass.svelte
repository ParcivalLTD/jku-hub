<script lang="ts">
  import type { HubEvent } from '#lib/api/types.ts';
  import { countdown } from '#lib/countdown.ts';
  import { eventMeta, nowAndNext } from '#lib/events.ts';
  import { clock } from '#lib/state/clock.svelte.ts';
  import { dateKey, formatRelativeDay, formatTimeRange } from '#lib/time.ts';
  import CourseLink from './CourseLink.svelte';
  import Icon from './Icon.svelte';
  import OldNew from './OldNew.svelte';
  import RoomLine from './RoomLine.svelte';
  import StatusBadge from './StatusBadge.svelte';

  interface Props {
    today: HubEvent[];
    nextEvent: HubEvent | null;
    /** Off on the course's own page. */
    linked?: boolean;
  }
  let { today, nextEvent, linked = true }: Props = $props();

  const view = $derived(nowAndNext(today, nextEvent, clock.now));
</script>

{#snippet entry(event: HubEvent, label: string, main: boolean)}
  {@const count = countdown(event.start, event.end, clock.now)}
  {@const meta = eventMeta(event)}
  <div class="flex flex-wrap items-start gap-x-6 gap-y-2 px-5 py-[1.125rem]">
    <div class="min-w-0 flex-1 basis-64 space-y-1">
      <div class="flex flex-wrap items-center gap-x-3 gap-y-1">
        <span
          class="inline-flex items-center gap-1.5 text-xs font-semibold tracking-[0.04em] text-accent uppercase"
        >
          <Icon name={event.kind === 'exam' ? 'alert' : 'clock'} />{label}
        </span>
        <StatusBadge {event} />
      </div>
      <h2 class={['leading-snug font-semibold wrap-anywhere', main && 'text-xl']}>
        <CourseLink courseKey={linked ? event.course_key : null}>{event.title}</CourseLink>
      </h2>
      {#if meta}<p class="text-sm wrap-anywhere text-soft">{meta}</p>{/if}
      <RoomLine {event} />
      {#if event.change && (event.status === 'moved' || event.status === 'room_changed')}
        <OldNew change={event.change} />
      {/if}
    </div>
    <div class={['flex flex-wrap items-baseline gap-x-2 tabular-nums', 'sm:block sm:text-right']}>
      <p class="text-sm text-soft">{count.label}</p>
      <p
        role="timer"
        class={[
          'leading-tight font-semibold tracking-[-0.01em]',
          main ? 'text-[1.75rem]' : 'text-lg',
        ]}
      >
        {count.value}
      </p>
      <p class="text-sm text-soft">
        {formatRelativeDay(dateKey(event.start), clock.today)},
        {formatTimeRange(event.start, event.end)}
      </p>
    </div>
  </div>
{/snippet}

<section class="card widget divide-y divide-line overflow-hidden p-0" aria-label="Next class">
  {#each view.running as event (event.id)}
    {@render entry(event, event.kind === 'exam' ? 'Prüfung now' : 'Now', false)}
  {/each}
  {#if view.next}
    {@render entry(view.next, view.next.kind === 'exam' ? 'Next: Prüfung' : 'Next class', true)}
  {:else}
    <p class="px-5 py-[1.125rem] text-soft">
      {view.running.length > 0 ? 'No further class known.' : 'No upcoming class known.'}
    </p>
  {/if}
</section>
