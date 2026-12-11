<script lang="ts">
  import { resolve } from '$app/paths';
  import { page } from '$app/state';
  import type { ChatThreadInfo } from '#lib/api/types.ts';
  import ChatList from './ChatList.svelte';
  import Icon from './Icon.svelte';
  import SearchBox from './SearchBox.svelte';
  import { logout, status } from './session.svelte.ts';
  import { currentOf, MORE_NAV, SETTINGS, TOOLS, type NavItem } from './shell.ts';
  import ThemePicker from './ThemePicker.svelte';

  interface Props {
    open: boolean;
    onclose: () => void;
    healthOpen: boolean;
    onhealth: () => void;
    onhelp: () => void;
    ondelete: (thread: ChatThreadInfo) => void;
  }
  let { open, onclose, healthOpen, onhealth, onhelp, ondelete }: Props = $props();

  let sheet: HTMLDialogElement;

  $effect(() => {
    if (open && !sheet.open) sheet.showModal();
    else if (!open && sheet.open) sheet.close();
  });

  // As in Dialog.svelte: the owner decides at once on Escape or a click outside.
  function oncancel(event: Event): void {
    event.preventDefault();
    onclose();
  }
</script>

{#snippet row(item: NavItem)}
  {@const current = currentOf(page.url.pathname, resolve(item.path))}
  <li>
    <a
      href={resolve(item.path)}
      aria-current={current}
      class={['grouped-row', current && 'bg-accent-wash font-semibold']}
    >
      <span class={current ? 'text-accent' : 'text-soft'}>
        <Icon name={item.icon} size="22px" />
      </span>
      <span class="min-w-0 flex-1">{item.label}</span>
      <span class="text-soft"><Icon name="right" /></span>
    </a>
  </li>
{/snippet}

<!-- The native dialog traps focus, closes on Escape and gives the focus back afterwards. -->
<dialog
  bind:this={sheet}
  id="more-sheet"
  aria-labelledby="more-sheet-title"
  closedby="any"
  {oncancel}
  onclose={() => {
    if (!sheet.open) onclose();
  }}
  class="glass sheet"
>
  <header class="sheet-header flex items-center gap-3 px-5 pt-2 pb-3">
    <span class="mx-auto mb-1 block h-1.5 w-10 rounded-full bg-line-strong/50" aria-hidden="true"
    ></span>
  </header>
  <div class="-mt-2 flex items-center px-5 pb-3">
    <h2 id="more-sheet-title" class="flex-1 text-xl font-bold">More</h2>
    <button type="button" class="btn font-semibold" onclick={onclose}>Done</button>
  </div>

  <div class="space-y-5 px-4 pb-[calc(1.5rem+env(safe-area-inset-bottom,0px))]">
    <SearchBox />

    <nav aria-label="More places" class="space-y-5">
      <ul class="card grouped" style:--row-inset="3.25rem">
        {#each MORE_NAV as item (item.path)}{@render row(item)}{/each}
      </ul>
      <section aria-labelledby="more-tools" class="space-y-1.5">
        <h3 id="more-tools" class="section-label">Tools</h3>
        <ul class="card grouped" style:--row-inset="3.25rem">
          {#each TOOLS as item (item.path)}{@render row(item)}{/each}
        </ul>
      </section>
    </nav>

    <section aria-labelledby="more-chats" class="space-y-1.5">
      <h3 id="more-chats" class="section-label">Recent chats</h3>
      <div class="card"><ChatList {ondelete} /></div>
    </section>

    <section aria-label="App" class="space-y-3">
      <ul class="card grouped" style:--row-inset="3.25rem">
        <li>
          <button
            type="button"
            class="grouped-row"
            aria-haspopup="dialog"
            aria-expanded={healthOpen}
            onclick={onhealth}
          >
            <span class={status.tone || 'text-soft'}>
              <Icon name={status.icon} size="22px" spin={status.spinning} />
            </span>
            <span class="min-w-0 flex-1">Status</span>
            <span class={['truncate text-sm', status.tone || 'text-soft']}>
              <span class="sr-only">Sources: </span>{status.summary.text}
            </span>
          </button>
        </li>
        <li>
          <button type="button" class="grouped-row" aria-haspopup="dialog" onclick={onhelp}>
            <span class="w-[22px] text-center font-mono font-semibold text-soft" aria-hidden="true">
              ?
            </span>
            <span class="min-w-0 flex-1">Keyboard shortcuts</span>
          </button>
        </li>
        {@render row(SETTINGS)}
      </ul>
      <div class="px-1">
        <p class="section-label px-3 pb-1.5" aria-hidden="true">Theme</p>
        <ThemePicker />
      </div>
      <div class="card">
        <button
          type="button"
          class="grouped-row font-medium text-bad"
          disabled={logout.busy}
          onclick={() => logout.run()}
        >
          <Icon name="out" size="22px" />{logout.busy ? 'Logging out…' : 'Log out'}
        </button>
      </div>
      {#if logout.error}
        <p role="alert" class="px-1 text-sm font-medium text-bad">{logout.error}</p>
      {/if}
    </section>
  </div>
</dialog>

<style>
  .sheet {
    position: fixed;
    inset: auto 0 0 0;
    width: 100%;
    max-width: 40rem;
    max-height: 85dvh;
    margin: auto auto 0;
    padding: 0;
    overflow-y: auto;
    overscroll-behavior: contain;
    border-bottom: 0;
    border-radius: 28px 28px 0 0;
    background-color: color-mix(in srgb, var(--c-glass) 35%, var(--c-page));
    color: var(--c-ink);
  }

  .sheet[open] {
    animation: sheet-up 340ms cubic-bezier(0.32, 1.12, 0.64, 1);
  }

  @keyframes sheet-up {
    from {
      transform: translateY(100%);
    }
  }

  @media (prefers-reduced-motion: reduce) {
    .sheet[open] {
      animation: none;
    }
  }
</style>
