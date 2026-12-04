<script lang="ts">
  import { afterNavigate } from '$app/navigation';
  import { resolve } from '$app/paths';
  import { page } from '$app/state';
  import { api, errorMessage } from '#lib/api/client.ts';
  import type { Level } from '#lib/health.ts';
  import { forgetSavedData } from '#lib/pwa.ts';
  import { connectors } from '#lib/state/connectors.svelte.ts';
  import { offline } from '#lib/state/offline.svelte.ts';
  import { studyTimer } from '#lib/state/timer.svelte.ts';
  import { theme } from '#lib/state/theme.svelte.ts';
  import { sentence } from '#lib/time.ts';
  import type { ThemeChoice } from '#lib/theme.ts';
  import Icon, { type IconName } from './Icon.svelte';
  import SearchBox from './SearchBox.svelte';
  import TimerIndicator from './TimerIndicator.svelte';

  interface Props {
    onhealth: () => void;
    onhelp: () => void;
    healthOpen: boolean;
  }
  let { onhealth, onhelp, healthOpen }: Props = $props();

  const NAV = [
    { path: '/(app)', label: 'Today' },
    { path: '/(app)/week', label: 'Week' },
    { path: '/(app)/deadlines', label: 'Deadlines' },
    { path: '/(app)/courses', label: 'Courses' },
  ] as const;
  /** In the row from md on, behind "More" where the screen is too narrow for them. */
  const SECONDARY = [
    { path: '/(app)/exams', label: 'Exams' },
    { path: '/(app)/grades', label: 'Grades' },
    { path: '/(app)/news', label: 'News' },
  ] as const;
  /** Always behind "More". */
  const EXTRA = [
    { path: '/(app)/planner', label: 'Planner' },
    { path: '/(app)/mensa', label: 'Mensa' },
    { path: '/(app)/rooms', label: 'Rooms' },
    { path: '/(app)/timer', label: 'Study timer' },
    { path: '/(app)/settings', label: 'Settings' },
  ] as const;

  type NavItem = (typeof NAV)[number] | (typeof SECONDARY)[number] | (typeof EXTRA)[number];

  /** "page" on the area's own page, "true" on a page below it, such as a single course. */
  function currentOf(item: NavItem): 'page' | 'true' | undefined {
    const path = resolve(item.path);
    if (page.url.pathname === path) return 'page';
    return path !== '/' && page.url.pathname.startsWith(`${path}/`) ? 'true' : undefined;
  }

  const inSecondary = $derived(SECONDARY.find((item) => currentOf(item)));
  const inExtra = $derived(EXTRA.find((item) => currentOf(item)));
  let moreOpen = $state(false);
  afterNavigate(() => {
    moreOpen = false;
  });

  const HEALTH_ICONS: Record<Level, IconName> = {
    good: 'check',
    info: 'dots',
    warn: 'alert',
    bad: 'alert',
  };
  const THEMES: Record<ThemeChoice, { icon: IconName; label: string }> = {
    system: { icon: 'screen', label: 'Theme: same as system' },
    light: { icon: 'sun', label: 'Theme: light' },
    dark: { icon: 'moon', label: 'Theme: dark' },
  };

  const summary = $derived(
    offline.active ? { level: 'warn' as const, text: 'Offline' } : connectors.summary,
  );

  let logoutError = $state<string | null>(null);
  let loggingOut = $state(false);

  async function logout(): Promise<void> {
    loggingOut = true;
    logoutError = null;
    // Before and after: whatever happens to the request, nothing kept stays behind.
    await forgetSavedData();
    try {
      await api.logout();
      await forgetSavedData();
      // A full page load drops everything that is still in memory.
      window.location.assign(resolve('/login'));
    } catch (error) {
      logoutError = `You are still logged in. ${sentence(errorMessage(error))} The data kept for offline reading was deleted.`;
      loggingOut = false;
    }
  }
</script>

{#snippet link(item: NavItem)}
  {@const current = currentOf(item)}
  <a
    href={resolve(item.path)}
    aria-current={current}
    class={[
      'border-b-2 px-1 py-2.5 min-[360px]:px-1.5 sm:px-3',
      current
        ? 'border-accent font-semibold text-ink'
        : 'border-transparent text-soft hover:text-ink',
    ]}
  >
    {item.label}
  </a>
{/snippet}

<header class="border-b border-line bg-card">
  <div class="mx-auto flex max-w-6xl flex-wrap items-center gap-x-2 px-4 sm:gap-x-5">
    <a href={resolve('/(app)')} class="py-2.5 font-bold tracking-tight">JKU Hub</a>

    <div class="order-1 w-full pb-2 sm:order-none sm:w-72 sm:pb-0 lg:w-96">
      <SearchBox />
    </div>

    <div class="-mr-2 ml-auto flex items-center sm:gap-0.5">
      <TimerIndicator />
      <button
        type="button"
        class={[
          'btn btn-quiet px-1.5 sm:px-3',
          summary.level === 'warn' && 'text-warn',
          summary.level === 'bad' && 'text-bad',
        ]}
        aria-haspopup="dialog"
        aria-expanded={healthOpen}
        onclick={onhealth}
      >
        <Icon
          name={offline.active
            ? 'offline'
            : connectors.anyRunning
              ? 'sync'
              : HEALTH_ICONS[summary.level]}
          spin={connectors.anyRunning && !offline.active}
        />
        <span class="sr-only">Sources: </span>
        <!-- Next to a running study timer there is room for the icon only on a phone. -->
        <span class={studyTimer.running ? 'max-sm:sr-only' : 'max-[359px]:sr-only'}>
          {summary.text}
        </span>
      </button>
      <button
        type="button"
        class="btn btn-quiet px-2"
        onclick={() => theme.cycle()}
        title="{THEMES[theme.choice].label} (click to change)"
      >
        <Icon name={THEMES[theme.choice].icon} size="1.15rem" />
        <span class="sr-only">{THEMES[theme.choice].label}</span>
      </button>
      <button
        type="button"
        class="btn btn-quiet px-2.5 font-semibold"
        onclick={onhelp}
        title="Keyboard shortcuts"
        aria-haspopup="dialog"
      >
        <span aria-hidden="true">?</span><span class="sr-only">Keyboard shortcuts</span>
      </button>
      <button
        type="button"
        class="btn btn-quiet px-2"
        onclick={logout}
        disabled={loggingOut}
        title="Log out of JKU Hub"
      >
        <Icon name="out" size="1.15rem" /><span class="sr-only">Log out of JKU Hub</span>
      </button>
    </div>

    <nav
      aria-label="Main"
      class="order-2 flex w-full flex-wrap justify-between border-t border-line text-[0.95rem] min-[360px]:text-base sm:-mx-3 sm:w-[calc(100%+1.5rem)] sm:justify-start sm:border-0"
    >
      {#each NAV as item (item.path)}{@render link(item)}{/each}
      <div class="hidden md:contents">
        {#each SECONDARY as item (item.path)}{@render link(item)}{/each}
      </div>
      <button
        type="button"
        class={[
          'inline-flex items-center gap-1 border-b-2 px-1 py-2.5 min-[360px]:px-1.5 sm:px-3',
          inExtra && 'border-accent font-semibold text-ink',
          !inExtra &&
            inSecondary &&
            'border-accent font-semibold text-ink md:border-transparent md:font-normal md:text-soft',
          !inExtra && !inSecondary && 'border-transparent text-soft hover:text-ink',
        ]}
        aria-expanded={moreOpen}
        aria-controls="nav-more"
        onclick={() => (moreOpen = !moreOpen)}
      >
        {#if inExtra}
          {inExtra.label}<span class="sr-only"> (current), more areas</span>
        {:else if inSecondary}
          <span class="md:hidden">
            {inSecondary.label}<span class="sr-only"> (current), more areas</span>
          </span>
          <span class="hidden md:inline">More<span class="sr-only"> areas</span></span>
        {:else}
          More<span class="sr-only"> areas</span>
        {/if}
        <span class={['inline-flex', moreOpen && 'rotate-180']}>
          <Icon name="down" size="0.85em" />
        </span>
      </button>
      <div
        id="nav-more"
        class={['w-full flex-wrap gap-x-4 border-t border-line', moreOpen ? 'flex' : 'hidden']}
      >
        <div class="contents md:hidden">
          {#each SECONDARY as item (item.path)}{@render link(item)}{/each}
        </div>
        {#each EXTRA as item (item.path)}{@render link(item)}{/each}
      </div>
    </nav>
  </div>
  {#if logoutError}
    <p role="alert" class="mx-auto max-w-6xl px-4 pb-2 text-sm font-medium text-bad">
      {logoutError}
    </p>
  {/if}
</header>
