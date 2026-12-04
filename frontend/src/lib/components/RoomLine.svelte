<script lang="ts">
  import type { HubEvent } from '#lib/api/types.ts';
  import { otherRoomName, roomName } from '#lib/events.ts';
  import { externalUrl } from '#lib/links.ts';
  import ExternalLink from './ExternalLink.svelte';
  import Icon from './Icon.svelte';

  interface Props {
    event: Pick<HubEvent, 'room' | 'location'>;
  }
  let { event }: Props = $props();

  const name = $derived(roomName(event));
  const building = $derived(event.room?.building_name ?? null);
  const other = $derived(otherRoomName(event));
  const map = $derived(externalUrl(event.room?.map_url));
</script>

<p class="flex flex-wrap items-center gap-x-1.5 text-sm text-soft">
  <span class="text-faint"><Icon name="pin" /></span>
  {#if name}
    <span class="font-medium wrap-anywhere text-ink">{name}</span>
    {#if other}<span class="wrap-anywhere">({other})</span>{/if}
    {#if building}<span class="wrap-anywhere">· {building}</span>{/if}
    {#if map}
      <ExternalLink
        url={map}
        hint="{building ?? name}, opens in a new tab"
        class="ml-1 whitespace-nowrap"
      >
        <span class="inline-flex items-center gap-1">Map<Icon name="external" size="0.8em" /></span>
      </ExternalLink>
    {/if}
  {:else}
    <span>No room given</span>
  {/if}
</p>
