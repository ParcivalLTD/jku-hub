<script lang="ts">
  import type { EventStatus, HubEvent } from '#lib/api/types.ts';
  import { statusLabel } from '#lib/events.ts';
  import Icon, { type IconName } from './Icon.svelte';

  interface Props {
    event: Pick<HubEvent, 'status' | 'change'>;
    compact?: boolean;
    /** The label is then only read out. */
    iconOnly?: boolean;
  }
  let { event, compact = false, iconOnly = false }: Props = $props();

  const ICONS: Record<EventStatus, IconName> = {
    scheduled: 'check',
    cancelled: 'ban',
    moved: 'swap',
    room_changed: 'pin',
    new: 'plus',
  };
  const label = $derived(statusLabel(event));
</script>

{#if label}
  <span
    class={[
      'inline-flex items-center gap-1 font-semibold',
      compact
        ? 'text-[0.72rem] leading-tight'
        : 'rounded-lg px-[0.4375rem] text-xs leading-5 whitespace-nowrap',
      !compact && event.status === 'cancelled' && 'bg-bad-wash',
      !compact && (event.status === 'moved' || event.status === 'room_changed') && 'bg-warn-wash',
      !compact && event.status === 'new' && 'bg-accent-wash',
      event.status === 'cancelled' && 'text-bad',
      (event.status === 'moved' || event.status === 'room_changed') && 'text-warn',
      event.status === 'new' && 'text-accent',
    ]}
  >
    <Icon name={ICONS[event.status]} />
    <span class={[iconOnly && 'sr-only']}>{label}</span>
  </span>
{/if}
