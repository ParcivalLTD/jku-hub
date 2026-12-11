<script lang="ts">
  import { afterNavigate, beforeNavigate, goto } from '$app/navigation';
  import { resolve } from '$app/paths';
  import { page, updated } from '$app/state';
  import { onMount, tick } from 'svelte';
  import { MediaQuery } from 'svelte/reactivity';
  import HealthPanel from '#lib/components/HealthPanel.svelte';
  import HelpDialog from '#lib/components/HelpDialog.svelte';
  import Icon from '#lib/components/Icon.svelte';
  import ChatDeleteDialog from '#lib/components/ChatDeleteDialog.svelte';
  import ChatsPopover from '#lib/components/ChatsPopover.svelte';
  import MoreSheet from '#lib/components/MoreSheet.svelte';
  import Rail from '#lib/components/Rail.svelte';
  import TabBar from '#lib/components/TabBar.svelte';
  import TimerIndicator from '#lib/components/TimerIndicator.svelte';
  import { logout } from '#lib/components/session.svelte.ts';
  import type { ChatThreadInfo } from '#lib/api/types.ts';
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
  // From 1024px on (Tailwind's lg) a floating icon rail on the left; below that a floating tab
  // bar with a More sheet. Only one of them exists at a time, so that the search field (in the
  // rail's search panel or in the sheet) and its id stay unique.
  const wide = new MediaQuery('min-width: 64rem');
  /** A logout that failed on a wide screen: the rail's More menu may be closed by now. */
  const logoutFailed = $derived(wide.current && logout.error !== null);
  const banners = $derived(
    offline.active || updated.current || connectors.needsLogin || logoutFailed,
  );
  /** The page fills the height and scrolls inside itself (see App.PageData). */
  const fullHeight = $derived(page.data.fullHeight === true);

  let searchOpen = $state(false);
  let moreOpen = $state(false);
  /** The chat to delete once confirmed. */
  let deleting = $state.raw<ChatThreadInfo | null>(null);

  afterNavigate(() => {
    searchOpen = false;
    moreOpen = false;
  });

  function newChat(): void {
    chat.clear();
    moreOpen = false;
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
    // Wide: the rail's search panel. Narrow: the field at the top of the More sheet.
    if (wide.current) searchOpen = true;
    else moreOpen = true;
    await tick();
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

{#if wide.current}
  <Rail
    bind:searchOpen
    {healthOpen}
    onhealth={() => (healthOpen = true)}
    onhelp={() => (helpOpen = true)}
  />
  <div class="fixed top-4 right-4 z-30 flex items-center gap-2">
    <TimerIndicator />
    <ChatsPopover ondelete={(thread: ChatThreadInfo) => (deleting = thread)} />
    <button
      type="button"
      class="glass inline-flex h-11 items-center gap-2 rounded-full px-4 text-sm font-semibold hover:text-accent focus-visible:rounded-full"
      onclick={newChat}
    >
      <Icon name="compose" size="1.25rem" />New chat
    </button>
  </div>
{:else}
  <TabBar {moreOpen} onmore={() => (moreOpen = true)} />
  <MoreSheet
    open={moreOpen}
    onclose={() => (moreOpen = false)}
    {healthOpen}
    onhealth={() => (healthOpen = true)}
    onhelp={() => (helpOpen = true)}
    ondelete={(thread: ChatThreadInfo) => (deleting = thread)}
  />
  <div class="fixed top-4 right-4 z-30 flex items-center gap-2">
    <TimerIndicator />
    <button
      type="button"
      class="glass shell-tip-anchor inline-flex size-11 items-center justify-center rounded-full focus-visible:rounded-full"
      aria-label="New chat"
      onclick={newChat}
    >
      <Icon name="compose" size="1.3rem" />
      <span class="shell-tip shell-tip-below" aria-hidden="true">New chat</span>
    </button>
  </div>
{/if}

<div class={['flex flex-col', fullHeight ? 'h-dvh' : 'min-h-dvh', wide.current && 'pl-[104px]']}>
  <!-- Glass cards at the top of the content column, below the floating buttons' band. -->
  <div class={['mx-auto w-full max-w-6xl space-y-2 px-4 lg:px-8', banners && 'pt-[4.5rem]']}>
    <div role="status" class="space-y-2">
      {#if offline.active}
        <div class="card flex flex-wrap items-center gap-x-3 gap-y-1.5 px-4 py-2.5 text-sm">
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
      {/if}
      {#if updated.current}
        <div class="card flex flex-wrap items-center gap-x-3 gap-y-1.5 px-4 py-2.5 text-sm">
          <span class="text-accent"><Icon name="info" size="1.15rem" /></span>
          <p class="min-w-0 flex-1 basis-56">A new version of JKU Hub is ready.</p>
          <button type="button" class="btn" onclick={() => window.location.reload()}>
            Reload
          </button>
        </div>
      {/if}
    </div>

    {#if logoutFailed}
      <div role="alert" class="card flex items-center gap-3 px-4 py-2.5 text-sm">
        <span class="text-bad"><Icon name="alert" size="1.15rem" /></span>
        <p class="min-w-0 flex-1 font-medium">{logout.error}</p>
      </div>
    {/if}

    {#if connectors.needsLogin}
      <div class="card flex flex-wrap items-center gap-x-3 gap-y-1.5 px-4 py-2.5 text-sm">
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
    {/if}
  </div>

  <!-- A flex column: a page with `fullHeight` grows into it with `flex min-h-0 flex-1 flex-col`. -->
  <main id="main" tabindex="-1" class="flex min-h-0 flex-1 flex-col outline-none">
    {#if fullHeight}
      {@render children()}
    {:else}
      <!-- Clear of the floating tab bar on narrow screens (--tabbar-space is 0 on wide ones). -->
      <div
        class={[
          'mx-auto w-full max-w-6xl px-4 pb-[calc(1.25rem+var(--tabbar-space))] lg:px-8 lg:pt-7 lg:pb-7',
          // Below 64rem the floating buttons sit in the top band: start below them.
          banners ? 'pt-5' : 'pt-[4.5rem]',
        ]}
      >
        {@render children()}
      </div>
    {/if}
  </main>
</div>

<!-- The pomodoro's phases are announced on every page. -->
<p role="status" class="sr-only">{pomodoro.announcement}</p>

<HealthPanel open={healthOpen} onclose={closeHealth} />
<HelpDialog open={helpOpen} onclose={() => (helpOpen = false)} />
<ChatDeleteDialog thread={deleting} onclose={() => (deleting = null)} />

<style>
  /* The floating buttons' labels: a small glass tag under an icon-only button, on hover and on
     keyboard focus (the rail places its own beside it). */
  :global(.shell-tip) {
    padding: 0.25rem 0.625rem;
    border: 1px solid var(--c-glass-border);
    border-radius: 10px;
    background-color: color-mix(in srgb, var(--c-glass) 30%, var(--c-page));
    box-shadow: var(--c-glass-shadow);
    color: var(--c-ink);
    font-size: 0.8125rem;
    font-weight: 500;
    line-height: 1.3;
    white-space: nowrap;
    pointer-events: none;
  }

  :global(.shell-tip-anchor) {
    position: relative;
  }

  :global(.shell-tip-below) {
    position: absolute;
    top: calc(100% + 8px);
    right: 0;
    z-index: 50;
    opacity: 0;
    transition: opacity 120ms ease;
  }

  :global(.shell-tip-anchor:is(:hover, :focus-visible) > .shell-tip-below) {
    opacity: 1;
  }

  /* An open popover takes the label's place. */
  :global(.shell-tip-anchor[aria-expanded='true'] > .shell-tip-below) {
    opacity: 0;
  }
</style>
