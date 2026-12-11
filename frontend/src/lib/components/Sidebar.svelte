<script lang="ts">
  import { goto } from '$app/navigation';
  import { resolve } from '$app/paths';
  import { page } from '$app/state';
  import { api, errorMessage } from '#lib/api/client.ts';
  import type { ChatThreadInfo } from '#lib/api/types.ts';
  import type { Level } from '#lib/health.ts';
  import { forgetSavedData } from '#lib/pwa.ts';
  import { chat, chatThreads } from '#lib/state/chat.svelte.ts';
  import { composerFocus } from '#lib/state/composer-focus.svelte.ts';
  import { connectors } from '#lib/state/connectors.svelte.ts';
  import { offline } from '#lib/state/offline.svelte.ts';
  import { theme } from '#lib/state/theme.svelte.ts';
  import { sentence } from '#lib/time.ts';
  import type { ThemeChoice } from '#lib/theme.ts';
  import Dialog from './Dialog.svelte';
  import ErrorNotice from './ErrorNotice.svelte';
  import Icon, { type IconName } from './Icon.svelte';
  import SearchBox from './SearchBox.svelte';
  import TimerIndicator from './TimerIndicator.svelte';

  interface Props {
    healthOpen: boolean;
    onhealth: () => void;
    onhelp: () => void;
    onnewchat: () => void;
  }
  let { healthOpen, onhealth, onhelp, onnewchat }: Props = $props();

  /** How many saved chats the sidebar lists. */
  const RECENT = 15;

  const NAV = [
    { path: '/(app)', label: 'Ask' },
    { path: '/(app)/today', label: 'Today' },
    { path: '/(app)/week', label: 'Week' },
    { path: '/(app)/deadlines', label: 'Deadlines' },
    { path: '/(app)/exams', label: 'Exams' },
    { path: '/(app)/grades', label: 'Grades' },
    { path: '/(app)/courses', label: 'Courses' },
    { path: '/(app)/news', label: "What's new" },
  ] as const;
  const TOOLS = [
    { path: '/(app)/planner', label: 'Planner' },
    { path: '/(app)/mensa', label: 'Mensa' },
    { path: '/(app)/rooms', label: 'Rooms' },
    { path: '/(app)/timer', label: 'Timer' },
  ] as const;
  const SETTINGS = { path: '/(app)/settings', label: 'Settings' } as const;

  type NavItem = (typeof NAV)[number] | (typeof TOOLS)[number] | typeof SETTINGS;

  /** "page" on the area's own page, "true" on a page below it, such as a single course. */
  function currentOf(item: NavItem): 'page' | 'true' | undefined {
    const path = resolve(item.path);
    if (page.url.pathname === path) return 'page';
    return path !== '/' && page.url.pathname.startsWith(`${path}/`) ? 'true' : undefined;
  }

  /** The thread on screen: the one in the address, or on Ask the one being written. */
  const openThread = $derived.by(() => {
    if (page.route.id === '/(app)/chat/[id]') return Number(page.params['id']);
    return page.route.id === '/(app)' ? chat.threadId : null;
  });
  const recent = $derived(chatThreads.list.slice(0, RECENT));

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

  // -- deleting a chat ---------------------------------------------------------------------
  let confirming = $state.raw<ChatThreadInfo | null>(null);
  let deleting = $state(false);
  let deleteError = $state<string | null>(null);

  const titleOf = (thread: ChatThreadInfo): string => thread.title.trim() || 'Untitled chat';

  function askDelete(thread: ChatThreadInfo): void {
    deleteError = null;
    confirming = thread;
  }

  function closeConfirm(): void {
    if (!deleting) confirming = null;
  }

  async function confirmDelete(): Promise<void> {
    if (!confirming) return;
    const { id } = confirming;
    const wasOpen = openThread === id;
    deleting = true;
    deleteError = null;
    try {
      await chatThreads.deleteThread(id);
    } catch (error) {
      deleteError = errorMessage(error);
      return;
    } finally {
      deleting = false;
    }
    confirming = null;
    if (wasOpen) await goto(resolve('/(app)'));
    composerFocus.request();
  }

  // -- logging out -------------------------------------------------------------------------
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
      'block rounded-lg px-2.5 py-1.5',
      current
        ? 'bg-accent-wash font-semibold text-ink'
        : 'text-soft hover:bg-sunken hover:text-ink',
    ]}
  >
    {item.label}
  </a>
{/snippet}

<div class="flex h-full min-h-0 flex-col">
  <div class="space-y-3 px-3 pt-3 pb-2">
    <a href={resolve('/(app)')} class="block px-1 text-lg font-bold tracking-tight">JKU Hub</a>
    <button type="button" class="btn btn-primary w-full" onclick={onnewchat}>
      <Icon name="plus" />New chat
    </button>
    <SearchBox />
  </div>

  <div class="relative min-h-0 flex-1 space-y-4 overflow-y-auto px-3 py-2">
    <nav aria-label="Main">
      <ul class="space-y-0.5">
        {#each NAV as item (item.path)}<li>{@render link(item)}</li>{/each}
      </ul>
    </nav>

    <nav aria-labelledby="sidebar-tools">
      <h2 id="sidebar-tools" class="px-2.5 pb-1 text-xs font-semibold text-faint">Tools</h2>
      <ul class="space-y-0.5">
        {#each TOOLS as item (item.path)}<li>{@render link(item)}</li>{/each}
      </ul>
    </nav>

    <section aria-labelledby="sidebar-chats">
      <h2 id="sidebar-chats" class="px-2.5 pb-1 text-xs font-semibold text-faint">Recent chats</h2>
      {#if chatThreads.error && recent.length === 0}
        <p class="px-2.5 text-sm text-soft">Could not load the chats.</p>
      {:else}
        <ul class="space-y-0.5">
          {#each recent as thread (thread.id)}
            {@const current = thread.id === openThread}
            <li
              class={[
                'group flex items-center rounded-lg',
                current ? 'bg-accent-wash' : 'hover:bg-sunken',
              ]}
            >
              <a
                href={resolve('/(app)/chat/[id]', { id: String(thread.id) })}
                aria-current={current ? 'page' : undefined}
                class={[
                  'min-w-0 flex-1 truncate py-1.5 pl-2.5 text-sm',
                  current ? 'font-semibold text-ink' : 'text-soft hover:text-ink',
                ]}
                title={titleOf(thread)}
              >
                {titleOf(thread)}
              </a>
              <button
                type="button"
                class={[
                  'btn btn-quiet min-h-0 px-2 py-1.5 text-faint hover:text-bad',
                  !current &&
                    'lg:opacity-0 lg:group-focus-within:opacity-100 lg:group-hover:opacity-100',
                ]}
                aria-haspopup="dialog"
                onclick={() => askDelete(thread)}
              >
                <Icon name="trash" /><span class="sr-only">Delete chat: {titleOf(thread)}</span>
              </button>
            </li>
          {:else}
            <li class="px-2.5 text-sm text-faint">No chats yet.</li>
          {/each}
        </ul>
      {/if}
    </section>
  </div>

  <div class="space-y-0.5 border-t border-line px-3 py-2">
    <TimerIndicator />
    <button
      type="button"
      class={[
        'flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-sm hover:bg-sunken',
        summary.level === 'warn' ? 'text-warn' : summary.level === 'bad' ? 'text-bad' : 'text-soft',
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
      <span class="min-w-0 flex-1 truncate">
        <span class="sr-only">Sources: </span>{summary.text}
      </span>
    </button>
    <div class="flex items-center gap-0.5">
      <a
        href={resolve(SETTINGS.path)}
        aria-current={currentOf(SETTINGS)}
        class={[
          'mr-auto rounded-lg px-2.5 py-1.5 text-sm',
          currentOf(SETTINGS)
            ? 'bg-accent-wash font-semibold text-ink'
            : 'text-soft hover:bg-sunken hover:text-ink',
        ]}
      >
        {SETTINGS.label}
      </a>
      <button
        type="button"
        class="btn btn-quiet px-2"
        onclick={() => theme.cycle()}
        title="{THEMES[theme.choice].label} (click to change)"
      >
        <Icon name={THEMES[theme.choice].icon} size="1.1rem" />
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
        <Icon name="out" size="1.1rem" /><span class="sr-only">Log out of JKU Hub</span>
      </button>
    </div>
    {#if logoutError}
      <p role="alert" class="px-1 pb-1 text-sm font-medium text-bad">{logoutError}</p>
    {/if}
  </div>
</div>

{#snippet confirmFooter()}
  <button type="button" class="btn btn-primary" disabled={deleting} onclick={confirmDelete}>
    <Icon name="trash" />{deleting ? 'Deleting…' : 'Delete'}
  </button>
  <button type="button" class="btn" onclick={closeConfirm}>Cancel</button>
{/snippet}

<Dialog
  open={confirming !== null}
  title="Delete this chat?"
  onclose={closeConfirm}
  footer={confirmFooter}
>
  <div class="space-y-2">
    {#if confirming}
      <p>
        <strong class="font-semibold wrap-anywhere">{titleOf(confirming)}</strong>
        and all its messages are deleted from JKU Hub. This cannot be undone.
      </p>
    {/if}
    {#if deleteError}
      <ErrorNotice title="Not deleted." message={deleteError} />
    {/if}
  </div>
</Dialog>
