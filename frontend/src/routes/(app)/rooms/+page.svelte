<script lang="ts">
  import { onMount } from 'svelte';
  import { api } from '#lib/api/client.ts';
  import type { Room, RoomsResponse } from '#lib/api/types.ts';
  import ErrorNotice from '#lib/components/ErrorNotice.svelte';
  import ExternalLink from '#lib/components/ExternalLink.svelte';
  import Icon from '#lib/components/Icon.svelte';
  import Skeleton from '#lib/components/Skeleton.svelte';
  import { externalUrl } from '#lib/links.ts';
  import { countText, filterBuildings, filterHalls, lookupQuery, MAX_LOOKUP } from '#lib/rooms.ts';
  import { reloadWhenStale } from '#lib/state/reload.svelte.ts';
  import { Resource } from '#lib/state/resource.svelte.ts';
  import { formatTime } from '#lib/time.ts';

  const resource = new Resource<RoomsResponse>();
  const data = $derived(resource.data);

  let text = $state('');
  const halls = $derived(filterHalls(data?.halls ?? [], text));
  const buildings = $derived(filterBuildings(data?.buildings ?? [], text));

  /** The last lookup, with the text it was for. */
  const lookup = new Resource<{ query: string; room: Room | null }>();
  let input = $state<HTMLInputElement>();

  async function load(): Promise<void> {
    await resource.load((signal) => api.rooms(signal));
  }

  async function runLookup(): Promise<void> {
    const query = lookupQuery(text);
    if (!query) {
      lookup.reset();
      input?.focus();
      return;
    }
    await lookup.load(async (signal) => ({ query, room: await api.lookupRoom(query, signal) }));
  }

  function onsubmit(event: SubmitEvent): void {
    event.preventDefault();
    void runLookup();
  }

  reloadWhenStale(
    () => void load(),
    () => resource.loadedAt,
  );
  onMount(() => {
    void load();
    return () => {
      resource.cancel();
      lookup.cancel();
    };
  });
</script>

<svelte:head><title>Rooms · JKU Hub</title></svelte:head>

{#snippet mapLink(url: string | null, name: string)}
  {#if externalUrl(url)}
    <ExternalLink {url} hint="map of {name}, opens in a new tab" class="whitespace-nowrap">
      <span class="inline-flex items-center gap-1">Map<Icon name="external" size="0.8em" /></span>
    </ExternalLink>
  {/if}
{/snippet}

<h1 class="large-title mb-6">Rooms</h1>

<form role="search" class="card mb-6 space-y-2 px-5 py-4" {onsubmit}>
  <label for="room-query" class="block font-medium">
    Find a hall or building, or look up a room
  </label>
  <div class="flex flex-wrap gap-2">
    <input
      bind:this={input}
      bind:value={text}
      id="room-query"
      type="text"
      class="field min-w-0 flex-1 basis-48"
      placeholder="S3 048, HS 1, Keplergebäude"
      maxlength={MAX_LOOKUP}
      autocomplete="off"
      autocapitalize="characters"
      spellcheck="false"
      enterkeyhint="search"
      aria-describedby="room-help"
    />
    <button type="submit" class="btn btn-primary" disabled={lookup.pending}>
      <Icon name="search" />{lookup.pending ? 'Looking up…' : 'Look up room'}
    </button>
  </div>
  <p id="room-help" class="text-sm text-faint">
    Typing filters the lists below. “Look up room” finds the building of a room number such as S3
    048.
  </p>

  <div aria-live="polite">
    {#if lookup.error}
      <ErrorNotice
        title="The lookup failed."
        message={lookup.error}
        onretry={runLookup}
        busy={lookup.pending}
      />
    {:else if lookup.data}
      {@const { query, room } = lookup.data}
      {#if room}
        <div class="rounded-lg bg-sunken px-3 py-2">
          <p class="font-semibold wrap-anywhere">
            {room.code ?? room.raw}
            {#if room.alias}<span class="font-normal text-soft">({room.alias})</span>{/if}
          </p>
          <p class="flex flex-wrap items-center gap-x-2 text-sm text-soft">
            <span class="text-faint"><Icon name="pin" /></span>
            <span class="wrap-anywhere">
              {room.building_name ?? 'Building not known'}{room.building_prefix
                ? ` (${room.building_prefix})`
                : ''}
            </span>
            {@render mapLink(room.map_url, room.building_name ?? room.raw)}
          </p>
        </div>
      {:else}
        <p class="rounded-lg bg-sunken px-3 py-2 wrap-anywhere text-soft">
          JKU Hub does not know the room “{query}”.
        </p>
      {/if}
    {/if}
  </div>
</form>

{#if resource.error}
  <div class="mb-3">
    <ErrorNotice
      title={data ? 'Could not refresh.' : 'Could not load the rooms.'}
      message={resource.error}
      note={data && resource.loadedAt ? `Showing data from ${formatTime(resource.loadedAt)}.` : ''}
      onretry={load}
      busy={resource.pending}
    />
  </div>
{/if}

{#if data}
  <div class="grid items-start gap-6 lg:grid-cols-2">
    <section aria-labelledby="halls">
      <h2 id="halls" class="section-label mb-2">
        Lecture halls
        <span class="font-normal tracking-normal normal-case">
          {countText(halls.length, data.halls.length, 'hall', 'halls')}
        </span>
      </h2>
      <div class="card">
        {#if halls.length > 0}
          <ul class="grouped">
            {#each halls as hall, i (i)}
              <li class="grouped-row flex-wrap">
                <span class="min-w-0 flex-1 basis-48">
                  <span class="block text-base font-medium wrap-anywhere">{hall.name}</span>
                  {#if hall.code || hall.building_name}
                    <span class="block text-sm wrap-anywhere text-soft">
                      {[hall.code, hall.building_name].filter(Boolean).join(' · ')}
                    </span>
                  {/if}
                </span>
                {@render mapLink(hall.map_url, hall.name)}
              </li>
            {/each}
          </ul>
        {:else}
          <p class="px-4 py-3 text-soft">
            {data.halls.length > 0 ? `No hall matches “${text.trim()}”.` : 'No halls known.'}
          </p>
        {/if}
      </div>
    </section>

    <section aria-labelledby="buildings">
      <h2 id="buildings" class="section-label mb-2">
        Buildings
        <span class="font-normal tracking-normal normal-case">
          {countText(buildings.length, data.buildings.length, 'building', 'buildings')}
        </span>
      </h2>
      <div class="card">
        {#if buildings.length > 0}
          <ul class="grouped" style:--row-inset="4.375rem">
            {#each buildings as building, i (i)}
              <li class="grouped-row">
                <span
                  class="min-w-11 rounded-lg bg-accent-wash px-1.5 py-0.5 text-center font-mono text-sm font-semibold text-accent"
                >
                  {building.prefix}
                </span>
                <span class="min-w-0 flex-1 text-base font-medium wrap-anywhere">
                  {building.name}
                </span>
                {@render mapLink(building.map_url, building.name)}
              </li>
            {/each}
          </ul>
        {:else}
          <p class="px-4 py-3 text-soft">
            {data.buildings.length > 0
              ? `No building matches “${text.trim()}”.`
              : 'No buildings known.'}
          </p>
        {/if}
      </div>
    </section>
  </div>
{:else if resource.pending || !resource.error}
  <div class="card"><Skeleton lines={8} label="Loading the rooms…" /></div>
{/if}
