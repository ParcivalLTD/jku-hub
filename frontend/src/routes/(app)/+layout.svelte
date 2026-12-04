<script lang="ts">
  import { beforeNavigate, goto } from '$app/navigation';
  import { resolve } from '$app/paths';
  import { updated } from '$app/state';
  import { onMount } from 'svelte';
  import Header from '#lib/components/Header.svelte';
  import HealthPanel from '#lib/components/HealthPanel.svelte';
  import HelpDialog from '#lib/components/HelpDialog.svelte';
  import Icon from '#lib/components/Icon.svelte';
  import { IDLE, isTyping, step, type GoTarget } from '#lib/shortcuts.ts';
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

  const ROUTES = {
    today: '/(app)',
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
    else if (action === 'search') focusSearch();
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

<Header {healthOpen} onhealth={() => (healthOpen = true)} onhelp={() => (helpOpen = true)} />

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
        <button type="button" class="btn" onclick={() => window.location.reload()}> Reload </button>
      </div>
    </div>
  {/if}
</div>

{#if connectors.needsLogin}
  <div class="border-b border-line bg-warn-wash">
    <div class="mx-auto flex max-w-6xl flex-wrap items-center gap-x-3 gap-y-1.5 px-4 py-2 text-sm">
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

<main id="main" tabindex="-1" class="mx-auto max-w-6xl px-4 py-5 outline-none">
  {@render children()}
</main>

<!-- The pomodoro's phases are announced on every page. -->
<p role="status" class="sr-only">{pomodoro.announcement}</p>

<HealthPanel open={healthOpen} onclose={closeHealth} />
<HelpDialog open={helpOpen} onclose={() => (helpOpen = false)} />
