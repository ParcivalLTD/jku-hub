<script lang="ts">
  import { afterNavigate, beforeNavigate, goto } from '$app/navigation';
  import { resolve } from '$app/paths';
  import { page, updated } from '$app/state';
  import { onMount, tick } from 'svelte';
  import { MediaQuery } from 'svelte/reactivity';
  import HealthPanel from '#lib/components/HealthPanel.svelte';
  import HelpDialog from '#lib/components/HelpDialog.svelte';
  import Icon from '#lib/components/Icon.svelte';
  import Sidebar from '#lib/components/Sidebar.svelte';
  import TimerIndicator from '#lib/components/TimerIndicator.svelte';
  import { IDLE, isTyping, step, type GoTarget } from '#lib/shortcuts.ts';
  import { chat, chatThreads } from '#lib/state/chat.svelte.ts';
  import { composerFocus } from '#lib/state/composer-focus.svelte.ts';
  import { clock } from '#lib/state/clock.svelte.ts';
  import { connectors } from '#lib/state/connectors.svelte.ts';
  import { offline } from '#lib/state/offline.svelte.ts';
  import { pomodoro } from '#lib/state/pomodoro.svelte.ts';
  import { focusSearch } from '#lib/state/search.svelte.ts';
  import { studyTimer } from '#lib/state/timer.svelte.ts';
  import { formatDateTime } from '#lib/time.ts';
  import type { LayoutProps } from './$types';

  let { children }: LayoutProps = $props();

  let helpOpen = $state(false);
  let healthOpen = $state(false);

  // Not $effect: these read state while starting and would run again on every change of it.
  onMount(() => clock.start());
  onMount(() => connectors.start());
  onMount(() => studyTimer.start());
  onMount(() => pomodoro.start());
  onMount(() => void chatThreads.refresh());

  // Back online: every page loads its data afresh instead of keeping the offline copy.
  offline.onBack(() => (connectors.dataVersion += 1));
  beforeNavigate(() => offline.forgetTimes());
  let retrying = $state(false);

  async function retry(): Promise<void> {
    retrying = true;
    try {
      await connectors.refresh();
    } finally {
      retrying = false;
    }
  }

  function onpageshow(event: PageTransitionEvent): void {
    // Restored from the back/forward cache, for example after a logout: load properly instead.
    if (event.persisted) window.location.reload();
  }

  // -- the shell ---------------------------------------------------------------------------
  // The sidebar is on screen from 1024px on (Tailwind's lg) and in a drawer below. It exists
  // once only, so that the search field's id stays unique.
  const wide = new MediaQuery('min-width: 64rem');
  /** The page fills the height and scrolls inside itself (see App.PageData). */
  const fullHeight = $derived(page.data.fullHeight === true);

  let drawerOpen = $state(false);
  let drawer = $state<HTMLDialogElement>();

  $effect(() => {
    if (!drawer) return;
    if (drawerOpen && !drawer.open) drawer.showModal();
    else if (!drawerOpen && drawer.open) drawer.close();
  });
  afterNavigate(() => {
    drawerOpen = false;
  });

  function newChat(): void {
    chat.clear();
    drawerOpen = false;
    void goto(resolve('/(app)')).then(() => composerFocus.request());
  }

  // -- keyboard shortcuts ------------------------------------------------------------------
  const ROUTES = {
    ask: '/(app)',
    today: '/(app)/today',
    week: '/(app)/week',
    deadlines: '/(app)/deadlines',
    courses: '/(app)/courses',
    exams: '/(app)/exams',
    grades: '/(app)/grades',
    news: '/(app)/news',
    planner: '/(app)/planner',
    mensa: '/(app)/mensa',
    rooms: '/(app)/rooms',
    timer: '/(app)/timer',
    settings: '/(app)/settings',
  } as const satisfies Record<GoTarget, string>;
  let chord = IDLE;

  async function openSearch(): Promise<void> {
    // Below 1024px the search field is in the drawer.
    if (!wide.current) {
      drawerOpen = true;
      await tick();
    }
    focusSearch();
  }

  function onkeydown(event: KeyboardEvent): void {
    if (event.defaultPrevented || event.repeat) return;
    if (document.querySelector('dialog[open]')) return;
    const { state, action } = step(chord, {
      key: event.key,
      ctrlKey: event.ctrlKey,
      metaKey: event.metaKey,
      altKey: event.altKey,
      typing: event.target instanceof HTMLElement && isTyping(event.target),
      time: event.timeStamp,
    });
    chord = state;
    if (!action) return;
    event.preventDefault();
    if (action === 'help') helpOpen = true;
    else if (action === 'search') void openSearch();
    else void goto(resolve(ROUTES[action]));
  }

  function closeHealth(): void {
    healthOpen = false;
    connectors.clearMessages();
  }
</script>

<svelte:window {onkeydown} {onpageshow} />

<a
  href="#main"
  class="sr-only focus:not-sr-only focus:absolute focus:top-2 focus:left-2 focus:z-30 focus:rounded focus:bg-card focus:px-3 focus:py-1.5"
>
  Skip to content
</a>

{#snippet sidebar()}
  <Sidebar
    {healthOpen}
    onhealth={() => (healthOpen = true)}
    onhelp={() => (helpOpen = true)}
    onnewchat={newChat}
  />
{/snippet}

{#if wide.current}
  <aside
    aria-label="JKU Hub"
    class="fixed inset-y-0 left-0 z-20 w-[260px] border-r border-line bg-sidebar"
  >
    {@render sidebar()}
  </aside>
{/if}

<div class={['flex flex-col', fullHeight ? 'h-dvh' : 'min-h-dvh', wide.current && 'pl-[260px]']}>
  {#if !wide.current}
    <header
      class="sticky top-0 z-10 flex items-center gap-1 border-b border-line bg-sidebar px-2 py-1.5"
    >
      <button
        type="button"
        class="btn btn-quiet px-2"
        aria-haspopup="dialog"
        aria-expanded={drawerOpen}
        aria-controls="drawer"
        onclick={() => (drawerOpen = true)}
      >
        <Icon name="menu" size="1.25rem" /><span class="sr-only">Menu</span>
      </button>
      <a href={resolve('/(app)')} class="px-1 py-1.5 font-bold tracking-tight">JKU Hub</a>
      <div class="ml-auto"><TimerIndicator /></div>
      <button type="button" class="btn btn-quiet px-2" title="New chat" onclick={newChat}>
        <Icon name="plus" size="1.25rem" /><span class="sr-only">New chat</span>
      </button>
    </header>

    <!-- The native dialog traps focus, closes on Escape and gives the focus back afterwards. -->
    <dialog
      id="drawer"
      bind:this={drawer}
      aria-label="Menu"
      closedby="any"
      oncancel={(event) => {
        event.preventDefault();
        drawerOpen = false;
      }}
      onclose={() => {
        if (!drawer?.open) drawerOpen = false;
      }}
      class="fixed inset-y-0 left-0 m-0 h-dvh max-h-none w-[min(18rem,88vw)] max-w-none overflow-visible border-r border-line bg-sidebar p-0 text-ink shadow-xl"
    >
      <button
        type="button"
        class="btn btn-quiet absolute top-2.5 right-2 z-10 px-2"
        aria-label="Close menu"
        onclick={() => (drawerOpen = false)}
      >
        <Icon name="cross" size="1.1rem" />
      </button>
      {@render sidebar()}
    </dialog>
  {/if}

  <div role="status">
    {#if offline.active}
      <div class="border-b border-line bg-warn-wash">
        <div
          class="mx-auto flex max-w-6xl flex-wrap items-center gap-x-3 gap-y-1.5 px-4 py-2 text-sm"
        >
          <span class="text-warn"><Icon name="offline" size="1.15rem" /></span>
          <p class="min-w-0 flex-1 basis-56">
            <strong class="font-semibold">
              Offline, data from {offline.since === null
                ? 'earlier'
                : formatDateTime(offline.since, clock.today)}.
            </strong>
            JKU Hub cannot be reached. Nothing can be changed now, and nothing is sent later.
          </p>
          <button type="button" class="btn" disabled={retrying} onclick={retry}>
            <Icon name="sync" spin={retrying} />{retrying ? 'Trying…' : 'Try again'}
          </button>
        </div>
      </div>
    {/if}
    {#if updated.current}
      <div class="border-b border-line bg-accent-wash">
        <div
          class="mx-auto flex max-w-6xl flex-wrap items-center gap-x-3 gap-y-1.5 px-4 py-2 text-sm"
        >
          <span class="text-accent"><Icon name="info" size="1.15rem" /></span>
          <p class="min-w-0 flex-1 basis-56">A new version of JKU Hub is ready.</p>
          <button type="button" class="btn" onclick={() => window.location.reload()}>
            Reload
          </button>
        </div>
      </div>
    {/if}
  </div>

  {#if connectors.needsLogin}
    <div class="border-b border-line bg-warn-wash">
      <div
        class="mx-auto flex max-w-6xl flex-wrap items-center gap-x-3 gap-y-1.5 px-4 py-2 text-sm"
      >
        <span class="text-warn"><Icon name="alert" size="1.15rem" /></span>
        <p class="min-w-0 flex-1 basis-56">
          The JKU session has expired. Some data is no longer updated until you log in again.
        </p>
        <button
          type="button"
          class="btn"
          disabled={connectors.loggingIn}
          onclick={() => {
            healthOpen = true;
            void connectors.relogin();
          }}
        >
          <Icon name="key" />
          {connectors.loggingIn ? 'Logging in…' : 'Log in to JKU again'}
        </button>
      </div>
    </div>
  {/if}

  <!-- A flex column: a page with `fullHeight` grows into it with `flex min-h-0 flex-1 flex-col`. -->
  <main id="main" tabindex="-1" class="flex min-h-0 flex-1 flex-col outline-none">
    {#if fullHeight}
      {@render children()}
    {:else}
      <div class="mx-auto w-full max-w-6xl px-4 py-5 lg:px-8 lg:py-7">
        {@render children()}
      </div>
    {/if}
  </main>
</div>

<!-- The pomodoro's phases are announced on every page. -->
<p role="status" class="sr-only">{pomodoro.announcement}</p>

<HealthPanel open={healthOpen} onclose={closeHealth} />
<HelpDialog open={helpOpen} onclose={() => (helpOpen = false)} />
