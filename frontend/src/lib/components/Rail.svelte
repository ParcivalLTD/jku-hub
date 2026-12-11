<script lang="ts">
  import { afterNavigate } from '$app/navigation';
  import { resolve } from '$app/paths';
  import { page } from '$app/state';
  import Icon from './Icon.svelte';
  import Popover from './Popover.svelte';
  import SearchBox from './SearchBox.svelte';
  import { logout, status } from './session.svelte.ts';
  import { currentOf, NAV, SETTINGS, TOOLS, type Current, type NavItem } from './shell.ts';
  import ThemePicker from './ThemePicker.svelte';

  interface Props {
    /** The search panel; the layout opens it for the "/" shortcut. */
    searchOpen: boolean;
    healthOpen: boolean;
    onhealth: () => void;
    onhelp: () => void;
  }
  let { searchOpen = $bindable(), healthOpen, onhealth, onhelp }: Props = $props();

  let moreOpen = $state(false);
  let searchButton = $state<HTMLButtonElement>();
  let moreButton = $state<HTMLButtonElement>();

  afterNavigate(() => {
    moreOpen = false;
  });

  /** A saved chat counts as below Ask. */
  function currentOfItem(item: NavItem): Current {
    const current = currentOf(page.url.pathname, resolve(item.path));
    if (current || item.path !== '/(app)') return current;
    return page.route.id === '/(app)/chat/[id]' ? 'true' : undefined;
  }

  // -- the sliding indicator under the current place ----------------------------------------
  let list = $state<HTMLDivElement>();
  let pillY = $state(0);
  let pillShown = $state(false);
  /** No slide into the first position. */
  let pillReady = $state(false);

  $effect(() => {
    void page.url.pathname;
    void page.route.id;
    const active = list?.querySelector<HTMLElement>('a[aria-current]');
    pillShown = active !== null && active !== undefined;
    if (active) pillY = active.offsetTop;
    if (!pillReady) requestAnimationFrame(() => (pillReady = true));
  });

  // An open panel covers the label's place.
  $effect(() => {
    if (searchOpen || moreOpen) tip = null;
  });

  // -- tooltips: one label, fixed to the right of the rail, so that the scrolling list does
  //    not clip it ---------------------------------------------------------------------------
  let tip = $state<{ text: string; top: number } | null>(null);

  function showTip(target: EventTarget | null, viaFocus: boolean): void {
    const element = target instanceof Element ? target.closest<HTMLElement>('[data-tip]') : null;
    if (!element || (viaFocus && !element.matches(':focus-visible'))) {
      if (!viaFocus) tip = null;
      return;
    }
    const box = element.getBoundingClientRect();
    tip = { text: element.dataset['tip'] ?? '', top: box.top + box.height / 2 };
  }
</script>

{#snippet place(item: NavItem)}
  {@const current = currentOfItem(item)}
  <li>
    <a
      href={resolve(item.path)}
      aria-current={current}
      aria-label={item.label}
      data-tip={item.label}
      class={[
        'rail-item relative z-[1]',
        current ? 'text-accent' : 'text-soft hover:bg-sunken',
        // The sliding pill is in the scrolling list only.
        current && item.path === SETTINGS.path && 'bg-accent-wash',
      ]}
    >
      <Icon name={item.icon} size="22px" />
    </a>
  </li>
{/snippet}

<aside
  aria-label="JKU Hub"
  class="glass fixed top-4 left-4 z-30 flex max-h-[calc(100dvh-32px)] w-[72px] flex-col rounded-[26px] p-3"
  onpointerover={(event) => showTip(event.target, false)}
  onpointerleave={() => (tip = null)}
  onfocusin={(event) => showTip(event.target, true)}
  onfocusout={() => (tip = null)}
>
  <a
    href={resolve('/(app)')}
    aria-label="JKU Hub, Ask"
    data-tip="JKU Hub"
    class="mb-3 flex size-12 shrink-0 items-center justify-center rounded-[15px] bg-accent-fill text-[0.95rem] font-bold tracking-tight text-on-accent focus-visible:rounded-[15px]"
  >
    <span aria-hidden="true">JKU</span>
  </a>

  <div bind:this={list} class="rail-scroll relative -mx-3 min-h-0 flex-1 overflow-y-auto px-3">
    <span
      class={['rail-pill', pillReady && 'rail-pill-ready']}
      style:transform="translateY({pillY}px)"
      style:opacity={pillShown ? 1 : 0}
      aria-hidden="true"
    ></span>
    <nav aria-label="Main">
      <ul class="flex flex-col gap-1">
        {#each NAV as item (item.path)}{@render place(item)}{/each}
      </ul>
    </nav>
    <hr class="mx-2 my-2.5 border-line" />
    <nav aria-label="Tools">
      <ul class="flex flex-col gap-1">
        {#each TOOLS as item (item.path)}{@render place(item)}{/each}
      </ul>
    </nav>
  </div>

  <div class="mt-2.5 flex shrink-0 flex-col gap-1 border-t border-line pt-2.5">
    <button
      bind:this={searchButton}
      type="button"
      class={['rail-item', searchOpen ? 'bg-accent-wash text-accent' : 'text-soft hover:bg-sunken']}
      aria-label="Search"
      aria-keyshortcuts="/"
      aria-expanded={searchOpen}
      aria-controls="search-panel"
      data-tip="Search  /"
      onclick={() => (searchOpen = !searchOpen)}
    >
      <Icon name="search" size="22px" />
    </button>
    <button
      type="button"
      class={['rail-item relative hover:bg-sunken', status.tone || 'text-soft']}
      aria-label="Sources: {status.summary.text}"
      aria-haspopup="dialog"
      aria-expanded={healthOpen}
      data-tip={status.summary.text}
      onclick={onhealth}
    >
      <Icon
        name={status.icon === 'check' || status.icon === 'dots' ? 'pulse' : status.icon}
        size="22px"
        spin={status.spinning}
      />
      {#if status.summary.level === 'warn' || status.summary.level === 'bad'}
        <span
          class={[
            'absolute top-2 right-2 size-2.5 rounded-full ring-2 ring-white/80',
            status.summary.level === 'bad' ? 'bg-bad' : 'bg-warn',
          ]}
          aria-hidden="true"
        ></span>
      {/if}
    </button>
    <ul class="flex flex-col">{@render place(SETTINGS)}</ul>
    <button
      bind:this={moreButton}
      type="button"
      class={['rail-item', moreOpen ? 'bg-accent-wash text-accent' : 'text-soft hover:bg-sunken']}
      aria-label="More"
      aria-expanded={moreOpen}
      aria-controls="rail-more"
      data-tip="More"
      onclick={() => (moreOpen = !moreOpen)}
    >
      <Icon name="dots" size="22px" />
    </button>
  </div>
</aside>

{#if tip}
  <span
    class="shell-tip shell-tip-shown fixed left-[100px] z-50 -translate-y-1/2"
    style:top="{tip.top}px"
    aria-hidden="true"
  >
    {tip.text}
  </span>
{/if}

<Popover
  open={searchOpen}
  id="search-panel"
  label="Search"
  trigger={searchButton}
  onclose={() => (searchOpen = false)}
  class="fixed top-4 left-[100px] z-40 w-[min(36rem,calc(100vw-120px))] origin-top-left p-3"
>
  <SearchBox />
</Popover>

<Popover
  open={moreOpen}
  id="rail-more"
  label="More"
  trigger={moreButton}
  onclose={() => (moreOpen = false)}
  class="fixed bottom-4 left-[100px] z-40 w-64 origin-bottom-left space-y-2 p-2"
>
  <button
    type="button"
    class="flex min-h-10 w-full items-center gap-3 rounded-xl px-3 text-left text-sm font-medium hover:bg-sunken"
    aria-haspopup="dialog"
    onclick={() => {
      moreOpen = false;
      // The dialog gives the focus back to what had it: the More button, not this hidden item.
      moreButton?.focus();
      onhelp();
    }}
  >
    <kbd class="w-5 text-center font-mono text-soft" aria-hidden="true">?</kbd>Keyboard shortcuts
  </button>
  <div class="px-1">
    <p class="px-2 pb-1 text-xs font-semibold text-soft" aria-hidden="true">Theme</p>
    <ThemePicker />
  </div>
  <button
    type="button"
    class="flex min-h-10 w-full items-center gap-3 rounded-xl px-3 text-left text-sm font-medium text-bad hover:bg-sunken"
    disabled={logout.busy}
    onclick={() => logout.run()}
  >
    <Icon name="out" size="1.25rem" />{logout.busy ? 'Logging out…' : 'Log out'}
  </button>
  <!-- A failed logout is shown in the layout, where it stays after this menu closes. -->
</Popover>

<style>
  .rail-item {
    display: flex;
    align-items: center;
    justify-content: center;
    width: 48px;
    height: 48px;
    border-radius: 15px;
    transition:
      background-color 160ms ease,
      color 160ms ease;
  }

  .rail-item:focus-visible {
    border-radius: 15px;
  }

  .rail-scroll {
    scrollbar-width: none;
  }

  .rail-pill {
    position: absolute;
    top: 0;
    left: 12px;
    width: 48px;
    height: 48px;
    border-radius: 15px;
    background: var(--c-accent-wash);
    pointer-events: none;
    transition: opacity 160ms ease;
  }

  /* Expressive: the pill slides with a slight overshoot, like a spring. */
  .rail-pill-ready {
    transition:
      transform 320ms cubic-bezier(0.34, 1.36, 0.64, 1),
      opacity 160ms ease;
  }

  @media (prefers-reduced-motion: reduce) {
    .rail-pill-ready {
      transition: none;
    }
  }
</style>
