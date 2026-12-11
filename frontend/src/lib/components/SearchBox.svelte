<script lang="ts">
  import { afterNavigate } from '$app/navigation';
  import { resolve } from '$app/paths';
  import { MAX_QUERY, resultText, type FoundHit, type HitTarget } from '#lib/search.ts';
  import { focusSearch, INPUT_ID, Search } from '#lib/state/search.svelte.ts';
  import ErrorNotice from './ErrorNotice.svelte';
  import Icon from './Icon.svelte';

  const search = new Search();
  let container: HTMLDivElement;

  const listOpen = $derived(search.expanded && search.count > 0);
  const status = $derived.by(() => {
    if (!search.expanded) return '';
    if (search.waiting) return 'Searching…';
    return search.error ? '' : resultText(search.count);
  });

  afterNavigate(() => search.close());

  const optionId = (index: number): string => `search-option-${index}`;

  function hrefOf(target: HitTarget): string {
    switch (target.type) {
      case 'course':
        return resolve('/(app)/courses/[key]', { key: target.param });
      case 'week':
        return resolve('/(app)/week');
      case 'deadlines':
        return resolve('/(app)/deadlines');
      case 'exams':
        return resolve('/(app)/exams');
      case 'grades':
        return resolve('/(app)/grades');
      case 'external':
        return target.url;
    }
  }

  function move(direction: 1 | -1): void {
    search.move(direction);
    if (search.active >= 0) {
      // The list may only just have been opened.
      requestAnimationFrame(() => {
        document.getElementById(optionId(search.active))?.scrollIntoView({ block: 'nearest' });
      });
    }
  }

  function onkeydown(event: KeyboardEvent): void {
    if (event.isComposing || event.ctrlKey || event.metaKey || event.altKey) return;
    switch (event.key) {
      case 'ArrowDown':
      case 'ArrowUp':
        event.preventDefault();
        move(event.key === 'ArrowDown' ? 1 : -1);
        break;
      case 'Enter':
        event.preventDefault();
        // A real click on a real link, so it opens the way links do.
        if (search.active >= 0) document.getElementById(optionId(search.active))?.click();
        else void search.run();
        break;
      case 'Escape':
        // With nothing left to close or clear, Escape passes on: it closes the panel or the
        // sheet the field is in.
        if (search.expanded) search.close();
        else if (search.text) search.clear();
        else break;
        event.preventDefault();
        break;
    }
  }

  function onfocusout(event: FocusEvent): void {
    if (!(event.relatedTarget instanceof Node) || !container.contains(event.relatedTarget)) {
      search.close();
    }
  }
</script>

{#snippet option(found: FoundHit)}
  <span class="min-w-0 flex-1">
    <span class="block font-medium wrap-anywhere">{found.hit.title}</span>
    {#if found.hit.subtitle}
      <span class="block text-sm wrap-anywhere text-faint">{found.hit.subtitle}</span>
    {/if}
  </span>
  {#if found.target?.type === 'external'}
    <span class="pt-0.5 text-faint">
      <Icon name="external" size="0.9em" /><span class="sr-only">opens in a new tab</span>
    </span>
  {/if}
{/snippet}

<div bind:this={container} role="search" class="relative" {onfocusout}>
  <label for={INPUT_ID} class="sr-only">Search courses, dates, deadlines, exams and grades</label>
  <span class="pointer-events-none absolute inset-y-0 left-2.5 flex items-center text-faint">
    <Icon name="search" size="1.05rem" />
  </span>
  <input
    id={INPUT_ID}
    type="text"
    role="combobox"
    class="field w-full pr-9 pl-9"
    placeholder="Search"
    inputmode="search"
    enterkeyhint="search"
    autocomplete="off"
    autocapitalize="off"
    spellcheck="false"
    maxlength={MAX_QUERY}
    aria-autocomplete="list"
    aria-haspopup="listbox"
    aria-keyshortcuts="/"
    aria-expanded={listOpen}
    aria-controls={listOpen ? 'search-results' : undefined}
    aria-activedescendant={listOpen && search.active >= 0 ? optionId(search.active) : undefined}
    value={search.text}
    oninput={(event) => search.type(event.currentTarget.value)}
    onfocus={() => (search.open = true)}
    onclick={() => (search.open = true)}
    {onkeydown}
  />
  {#if search.text}
    <button
      type="button"
      class="btn btn-quiet absolute inset-y-0 right-0 min-h-0 px-2"
      onclick={() => {
        search.clear();
        focusSearch();
      }}
    >
      <Icon name="cross" /><span class="sr-only">Clear search</span>
    </button>
  {:else}
    <kbd
      class="pointer-events-none absolute top-1/2 right-2 hidden -translate-y-1/2 rounded border border-line px-1.5 font-mono text-xs text-faint sm:block"
      aria-hidden="true"
    >
      /
    </kbd>
  {/if}

  <p role="status" class="sr-only">{status}</p>

  {#if search.expanded}
    <!-- Pressing the mouse here must not take the focus away from the field, and the Tab key
         must not stop at a scrolling list (Chromium would without the tabindex). -->
    <div
      class="card absolute top-full right-0 left-0 z-20 mt-1 max-h-[70dvh] overflow-y-auto shadow-xl sm:right-auto sm:w-[34rem]"
      role="presentation"
      tabindex="-1"
      onmousedown={(event) => event.preventDefault()}
    >
      {#if search.error}
        <div class="p-2">
          <ErrorNotice
            title="Search failed."
            message={search.error}
            onretry={() => void search.run()}
          />
        </div>
      {:else if status}
        <p class="border-b border-line px-3 py-1.5 text-sm text-faint" aria-hidden="true">
          {status}
        </p>
      {/if}
      {#if listOpen}
        <div id="search-results" role="listbox" aria-label="Search results" class="pb-1.5">
          {#each search.groups as group, g (group.kind)}
            <div role="group" aria-labelledby="search-group-{g}">
              <p
                id="search-group-{g}"
                role="presentation"
                class="px-3 pt-2 pb-0.5 text-xs font-semibold text-soft"
              >
                {group.label}
              </p>
              {#each group.hits as found (found.index)}
                {@const active = search.active === found.index}
                {@const look = [
                  'mx-1.5 flex items-start gap-2 rounded px-1.5 py-1',
                  active && 'bg-accent-wash outline-2 -outline-offset-2 outline-accent',
                ]}
                {#if found.target}
                  {@const href = hrefOf(found.target)}
                  {@const external = found.target.type === 'external'}
                  <!-- eslint-disable svelte/no-navigation-without-resolve -- see hrefOf -->
                  <a
                    {href}
                    id={optionId(found.index)}
                    role="option"
                    aria-selected={active}
                    tabindex="-1"
                    class={[look, 'hover:bg-sunken']}
                    target={external ? '_blank' : undefined}
                    rel={external ? 'noopener noreferrer' : undefined}
                    onclick={() => search.close()}
                  >
                    {@render option(found)}
                  </a>
                  <!-- eslint-enable svelte/no-navigation-without-resolve -->
                {:else}
                  <div
                    id={optionId(found.index)}
                    role="option"
                    aria-selected={active}
                    aria-disabled="true"
                    tabindex="-1"
                    class={[look, 'text-soft']}
                  >
                    {@render option(found)}
                  </div>
                {/if}
              {/each}
            </div>
          {/each}
        </div>
      {/if}
    </div>
  {/if}
</div>
