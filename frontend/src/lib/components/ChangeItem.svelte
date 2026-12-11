<script lang="ts">
  import type { ClassValue } from 'svelte/elements';
  import type { Change, ChangeKind, NewsChange } from '#lib/api/types.ts';
  import { changeLabel } from '#lib/events.ts';
  import { courseParam, externalUrl } from '#lib/links.ts';
  import { clock } from '#lib/state/clock.svelte.ts';
  import { formatDateTime, formatTime } from '#lib/time.ts';
  import CourseLink from './CourseLink.svelte';
  import ExternalLink from './ExternalLink.svelte';
  import Icon, { type IconName } from './Icon.svelte';
  import OldNew from './OldNew.svelte';

  interface Props {
    change: Change & Partial<Pick<NewsChange, 'course_key' | 'url'>>;
    /** On the news page the day is in the heading. */
    news?: boolean;
    /** Extra classes for the row, e.g. grouped-row in an inset grouped list. */
    class?: ClassValue;
  }
  let { change, news = false, class: className }: Props = $props();

  const ICONS: Partial<Record<ChangeKind, IconName>> = {
    added: 'plus',
    removed: 'ban',
    moved: 'swap',
    room_changed: 'pin',
    restored: 'check',
  };
  const removed = $derived(change.kind === 'removed');
  const label = $derived(changeLabel(change.kind, change.item_type));
  const url = $derived(externalUrl(change.url));
  const titleClass = $derived([removed && 'text-soft line-through']);
</script>

<li
  id={news ? `change-${change.id}` : undefined}
  class={['flex flex-col items-stretch gap-0.5 px-4 py-2.5', className]}
>
  <p
    class={[
      'flex items-center gap-1.5 text-xs font-semibold',
      removed ? 'text-bad' : change.kind === 'added' ? 'text-accent' : 'text-warn',
    ]}
  >
    <Icon name={ICONS[change.kind] ?? 'dots'} />
    {label}
    <span class="ml-auto font-normal whitespace-nowrap text-faint tabular-nums">
      <span class="sr-only">noticed</span>
      {news ? formatTime(change.detected_at) : formatDateTime(change.detected_at, clock.today)}
    </span>
  </p>
  <p class="font-medium wrap-anywhere">
    {#if url}
      <ExternalLink {url} hint="opens in a new tab" class={titleClass}>{change.title}</ExternalLink>
    {:else}
      <CourseLink courseKey={change.course_key} class={titleClass}>{change.title}</CourseLink>
    {/if}
  </p>
  <OldNew {change} />
  {#if url && courseParam(change.course_key)}
    <p class="text-sm text-faint">
      <CourseLink courseKey={change.course_key}>
        Course page<span class="sr-only"> for {change.title}</span>
      </CourseLink>
    </p>
  {/if}
</li>
