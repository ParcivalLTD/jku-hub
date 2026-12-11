<script lang="ts">
  import type { HubEvent } from '#lib/api/types.ts';
  import { oldTimeAndRoom, eventSummary, roomName } from '#lib/events.ts';
  import { clock } from '#lib/state/clock.svelte.ts';
  import {
    dateKey,
    formatDay,
    formatTime,
    formatTimeRange,
    minutesOfDay,
    weekdayName,
  } from '#lib/time.ts';
  import { hourRange, layoutEvents, type Placed } from '#lib/weekLayout.ts';
  import Icon from './Icon.svelte';
  import StatusBadge from './StatusBadge.svelte';

  interface Props {
    days: { date: string; events: HubEvent[] }[];
    onselect: (event: HubEvent) => void;
  }
  let { days, onselect }: Props = $props();

  /** Height of an hour, in rem. */
  const HOUR_REM = 4;

  const layouts = $derived(days.map((day) => layoutEvents(day.date, day.events)));
  const range = $derived(hourRange(layouts));
  const hours = $derived(
    Array.from({ length: range.to - range.from + 1 }, (_, i) => range.from + i),
  );
  const anyAllDay = $derived(layouts.some((day) => day.allDay.length > 0));
  const bodyHeight = $derived(`${(range.to - range.from) * HOUR_REM}rem`);
  const nowMinutes = $derived(minutesOfDay(clock.minute));

  // Empty weekend days get less room.
  const columns = $derived(
    `3rem ${layouts
      .map((day, i) =>
        i >= 5 && day.timed.length + day.allDay.length === 0
          ? 'minmax(0, 0.5fr)'
          : 'minmax(0, 1fr)',
      )
      .join(' ')}`,
  );

  /** On its second day an event is drawn from midnight, so only its end is worth saying. */
  function timeOn(event: HubEvent, date: string): string {
    if (dateKey(event.start) < date) return `until ${formatTime(event.end)}`;
    return formatTimeRange(event.start, event.end);
  }

  const rem = (minutes: number): string => `${((minutes - range.from * 60) / 60) * HOUR_REM}rem`;
  const left = (p: Placed<HubEvent>): string => `${(p.column / p.columns) * 100}%`;
  const width = (p: Placed<HubEvent>): string => `${100 / p.columns}%`;
</script>

{#snippet block(event: HubEvent, date: string, minutes: number | 'all-day')}
  {@const cancelled = event.status === 'cancelled'}
  {@const old = oldTimeAndRoom(event, clock.minute)}
  {@const room = roomName(event)}
  {@const oneLine = minutes === 'all-day' || minutes < 50}
  <button
    type="button"
    class={[
      'flex size-full flex-col justify-start overflow-hidden rounded-[10px] border px-2 text-left text-[0.78rem] leading-[1.3] text-ink transition-colors',
      oneLine ? 'py-0.5' : 'py-1 xl:py-1.5',
      cancelled
        ? 'hatched border-dashed border-line-strong bg-card text-soft'
        : event.kind === 'exam'
          ? 'border-2 border-accent bg-card'
          : 'border-transparent border-l-[3px] border-l-accent bg-accent-wash',
      'hover:border-accent',
    ]}
    title={eventSummary(event)}
    aria-label="{weekdayName(date, 'long')}: {eventSummary(event)}"
    onclick={() => onselect(event)}
  >
    {#if oneLine}
      <span class={['block w-full truncate', cancelled && 'line-through']}>
        <StatusBadge {event} compact iconOnly />
        {#if minutes !== 'all-day'}
          <span class="tabular-nums">{timeOn(event, date)}</span>
        {/if}
        <span class="font-semibold">{event.title}</span>
      </span>
    {:else}
      <StatusBadge {event} compact />
      <span class="block tabular-nums">
        {#if old.time}<del class="text-soft">{old.time}</del> <Icon name="arrow" />{/if}
        <span class={[cancelled && 'line-through']}>
          {timeOn(event, date)}
        </span>
      </span>
      <span
        lang="de"
        class={['block font-semibold wrap-anywhere hyphens-auto', cancelled && 'line-through']}
      >
        {#if event.kind === 'exam'}Prüfung:{/if}
        {event.title}
      </span>
      <span class="block wrap-break-word">
        {#if event.course_type}{event.course_type}{#if room || old.room}&nbsp;·
          {/if}{/if}
        {#if old.room}<del class="text-soft">{old.room}</del> <Icon name="arrow" />{/if}
        {#if room}<span class={[cancelled && 'line-through']}>{room}</span>{/if}
      </span>
    {/if}
  </button>
{/snippet}

{#snippet nowLine()}
  {#if nowMinutes >= range.from * 60 && nowMinutes <= range.to * 60}
    <div
      class="pointer-events-none absolute inset-x-0 border-t-2 border-accent"
      style:top={rem(nowMinutes)}
      aria-hidden="true"
    >
      <span class="absolute -top-[5px] -left-[5px] z-10 size-2 rounded-full bg-accent"></span>
    </div>
  {/if}
{/snippet}

<div class="card overflow-hidden" role="group" aria-label="Week grid">
  <div class="grid border-b border-line" style:grid-template-columns={columns}>
    <div></div>
    {#each layouts as day (day.date)}
      {@const isToday = day.date === clock.today}
      <h2
        class={[
          'border-l border-line px-2 py-2.5 text-[0.8125rem] font-semibold tracking-[0.04em] uppercase',
          isToday ? 'text-accent' : 'text-soft',
        ]}
      >
        {formatDay(day.date)}
        {#if isToday}<span class="text-xs font-semibold tracking-normal normal-case">
            Today
          </span>{/if}
      </h2>
    {/each}
  </div>

  {#if anyAllDay}
    <div class="grid border-b border-line" style:grid-template-columns={columns}>
      <div class="py-1 pr-1.5 text-right text-xs text-soft">all day</div>
      {#each layouts as day (day.date)}
        <div class="space-y-1 border-l border-line p-1">
          {#each day.allDay as event (event.id)}
            <div class="h-6">{@render block(event, day.date, 'all-day')}</div>
          {/each}
        </div>
      {/each}
    </div>
  {/if}

  <div class="grid" style:grid-template-columns={columns}>
    <div class="relative" style:height={bodyHeight} aria-hidden="true">
      {#each hours.slice(0, -1) as hour, i (hour)}
        <span
          class={['absolute right-1.5 text-xs text-soft tabular-nums', i > 0 && '-translate-y-1/2']}
          style:top={rem(hour * 60)}
        >
          {String(hour).padStart(2, '0')}:00
        </span>
      {/each}
    </div>
    {#each layouts as day (day.date)}
      <div class="relative border-l border-line" style:height={bodyHeight}>
        {#each hours.slice(1, -1) as hour (hour)}
          <div class="absolute inset-x-0 border-t border-line" style:top={rem(hour * 60)}></div>
        {/each}
        {#if day.date === clock.today}
          <!-- The line runs behind the events so that it never crosses their text. -->
          {@render nowLine()}
        {/if}
        {#each day.timed as placed (placed.item.id)}
          <div
            class="absolute p-0.5"
            style:top={rem(placed.span.start)}
            style:height="{((placed.span.end - placed.span.start) / 60) * HOUR_REM}rem"
            style:left={left(placed)}
            style:width={width(placed)}
          >
            {@render block(placed.item, day.date, placed.span.end - placed.span.start)}
          </div>
        {/each}
      </div>
    {/each}
  </div>
</div>
