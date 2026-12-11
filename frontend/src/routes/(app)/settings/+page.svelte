<script lang="ts">
  import { onMount, tick } from 'svelte';
  import { api, ApiError, errorMessage, isSilent } from '#lib/api/client.ts';
  import type { ChatStatus, Settings } from '#lib/api/types.ts';
  import AssistantDataNote from '#lib/components/AssistantDataNote.svelte';
  import CopyButton from '#lib/components/CopyButton.svelte';
  import Dialog from '#lib/components/Dialog.svelte';
  import ErrorNotice from '#lib/components/ErrorNotice.svelte';
  import Icon, { type IconName } from '#lib/components/Icon.svelte';
  import Skeleton from '#lib/components/Skeleton.svelte';
  import {
    feedLink,
    isLoopback,
    notificationState,
    ntfyTarget,
    testFailure,
    type SettingState,
  } from '#lib/settings.ts';
  import { clock } from '#lib/state/clock.svelte.ts';
  import { offline } from '#lib/state/offline.svelte.ts';
  import { reloadWhenStale } from '#lib/state/reload.svelte.ts';
  import { theme } from '#lib/state/theme.svelte.ts';
  import { ACCENTS, type AccentKey, type ThemeChoice } from '#lib/theme.ts';
  import { Resource } from '#lib/state/resource.svelte.ts';
  import { formatAgo, formatDateTime, formatTime, sentence } from '#lib/time.ts';

  const resource = new Resource<Settings>();
  const data = $derived(resource.data);

  // The assistant's state comes from its own endpoint and fails on its own.
  const assistant = new Resource<ChatStatus>();
  const loadAssistant = (): Promise<unknown> => assistant.load((signal) => api.chatStatus(signal));
  // English like the rest of the page: 245,889, not 245.889 with a German browser.
  const numbers = new Intl.NumberFormat('en-GB');

  function load(): Promise<unknown> {
    void loadAssistant();
    return resource.load((signal) => api.settings(signal));
  }

  // -- appearance ----------------------------------------------------------------------------
  const THEME_OPTIONS: { value: ThemeChoice; label: string; icon: IconName }[] = [
    { value: 'system', label: 'System', icon: 'screen' },
    { value: 'light', label: 'Light', icon: 'sun' },
    { value: 'dark', label: 'Dark', icon: 'moon' },
  ];
  const ACCENT_NAMES: Record<AccentKey, string> = {
    blue: 'Blue',
    purple: 'Purple',
    pink: 'Pink',
    orange: 'Orange',
    green: 'Green',
    graphite: 'Graphite',
  };

  // -- calendar feed --------------------------------------------------------------------------
  const origin = window.location.origin;
  const loopback = isLoopback(window.location.hostname);
  const link = $derived(data?.feed.enabled ? feedLink(origin, data.feed.path) : null);

  let linkField = $state<HTMLInputElement | null>(null);
  let feedHeading = $state<HTMLElement | null>(null);
  let feedNotice = $state('');
  let copyNote = $state<{ ok: boolean; text: string } | null>(null);

  /** The dialog that is open: "rotate" asks before a new link replaces the old one. */
  let confirming = $state<'rotate' | 'disable' | null>(null);
  let feedBusy = $state<'rotate' | 'disable' | null>(null);
  let feedError = $state<string | null>(null);

  function ask(action: 'rotate' | 'disable'): void {
    feedError = null;
    confirming = action;
  }

  function closeConfirm(): void {
    if (feedBusy === null) confirming = null;
  }

  function setFeed(feed: Settings['feed']): void {
    if (resource.data) resource.data = { ...resource.data, feed };
  }

  async function rotate(): Promise<void> {
    if (feedBusy !== null) return;
    const wasOn = data?.feed.enabled === true;
    feedBusy = 'rotate';
    feedError = null;
    copyNote = null;
    try {
      const { path } = await api.rotateFeed();
      setFeed({ enabled: true, path });
      confirming = null;
      feedNotice = wasOn
        ? 'A new link was created. The old link no longer works.'
        : 'The calendar feed is on. Copy the link into your calendar app.';
      await tick();
      linkField?.focus();
      linkField?.select();
    } catch (error) {
      if (!isSilent(error)) feedError = errorMessage(error);
    } finally {
      feedBusy = null;
    }
    void load();
  }

  async function disable(): Promise<void> {
    if (feedBusy !== null) return;
    feedBusy = 'disable';
    feedError = null;
    copyNote = null;
    try {
      await api.disableFeed();
      setFeed({ enabled: false, path: null });
      confirming = null;
      feedNotice = 'The calendar feed is off. The link no longer works.';
      await tick();
      feedHeading?.focus();
    } catch (error) {
      if (!isSilent(error)) feedError = errorMessage(error);
    } finally {
      feedBusy = null;
    }
    void load();
  }

  async function copy(): Promise<void> {
    if (!link) return;
    copyNote = null;
    try {
      // Not there without a secure context (plain HTTP from another device).
      await navigator.clipboard.writeText(link);
      copyNote = { ok: true, text: 'Copied.' };
    } catch {
      linkField?.focus();
      linkField?.select();
      copyNote = { ok: false, text: 'Could not copy here. The link is selected: press Ctrl+C.' };
    }
  }

  // -- notifications --------------------------------------------------------------------------
  const target = $derived(ntfyTarget(data?.notifications.target));
  let testBusy = $state(false);
  let testResult = $state<
    { ok: true; at: number } | { ok: false; title: string; detail: string }
  >();

  async function sendTest(): Promise<void> {
    if (testBusy) return;
    testBusy = true;
    testResult = undefined;
    try {
      await api.testNotification();
      testResult = { ok: true, at: clock.now };
    } catch (error) {
      if (!isSilent(error)) {
        const status = error instanceof ApiError ? error.status : null;
        testResult = { ok: false, title: testFailure(status), detail: errorMessage(error) };
      }
    } finally {
      testBusy = false;
    }
    // Last sent and last error have changed.
    void load();
  }

  // -- states ---------------------------------------------------------------------------------
  const LEVEL_ICON: Record<SettingState['level'], IconName> = {
    off: 'minus',
    good: 'check',
    warn: 'alert',
    bad: 'alert',
  };

  const onOff = (on: boolean): SettingState =>
    on ? { level: 'good', text: 'On' } : { level: 'off', text: 'Off' };

  reloadWhenStale(
    () => void load(),
    () => resource.loadedAt,
  );
  onMount(() => {
    void load();
    return () => {
      resource.cancel();
      assistant.cancel();
    };
  });
</script>

<svelte:head><title>Settings · JKU Hub</title></svelte:head>

{#snippet badge(state: SettingState)}
  <span
    class={[
      'inline-flex items-center gap-1 text-sm font-semibold whitespace-nowrap',
      state.level === 'off' && 'text-faint',
      state.level === 'good' && 'text-accent',
      state.level === 'warn' && 'text-warn',
      state.level === 'bad' && 'text-bad',
    ]}
  >
    <Icon name={LEVEL_ICON[state.level]} />{state.text}
  </span>
{/snippet}

{#snippet heading(id: string, title: string, state: SettingState)}
  <div class="flex flex-wrap items-center justify-between gap-x-3 border-b border-line px-4 py-2.5">
    <h2 {id} class="font-semibold">{title}</h2>
    {@render badge(state)}
  </div>
{/snippet}

{#snippet config(text: string)}
  <code class="rounded bg-sunken px-1 font-mono text-[0.85em] wrap-anywhere">{text}</code>
{/snippet}

{#snippet command(text: string)}
  <div class="flex flex-wrap items-center gap-2">
    <code class="rounded bg-sunken px-2 py-1 font-mono text-[0.85em] wrap-anywhere">{text}</code>
    <CopyButton {text} what="the command" />
  </div>
{/snippet}

<div class="mb-3">
  <h1 class="text-xl font-semibold">Settings</h1>
  <p class="text-soft">
    Everything here is off until it is switched on, and none of it sends anything to JKU.
  </p>
</div>

<p role="status" class="sr-only">{feedNotice}</p>

<!-- Appearance: kept in this browser, so it is there even when the settings cannot load. ---->
<section aria-labelledby="appearance" class="card mb-4">
  <div class="border-b border-line px-4 py-2.5">
    <h2 id="appearance" class="font-semibold">Appearance</h2>
  </div>
  <div class="flex flex-wrap gap-x-8 gap-y-4 px-4 py-3">
    <fieldset>
      <legend class="mb-1.5 text-sm font-medium">Theme</legend>
      <div class="segmented flex rounded-xl bg-sunken p-0.5">
        {#each THEME_OPTIONS as option (option.value)}
          <label class="segment">
            <input
              type="radio"
              name="theme"
              class="sr-only"
              value={option.value}
              checked={theme.choice === option.value}
              onchange={() => theme.setChoice(option.value)}
            />
            <Icon name={option.icon} />{option.label}
          </label>
        {/each}
      </div>
    </fieldset>

    <fieldset>
      <legend class="mb-1.5 text-sm font-medium">Accent colour</legend>
      <div class="flex flex-wrap gap-1">
        {#each ACCENTS as accent (accent)}
          <label class="swatch" title={ACCENT_NAMES[accent]}>
            <input
              type="radio"
              name="accent"
              class="sr-only"
              value={accent}
              checked={theme.accent === accent}
              onchange={() => theme.setAccent(accent)}
            />
            <span class="swatch-colour" data-accent={accent}></span>
            <span class="sr-only">{ACCENT_NAMES[accent]}</span>
          </label>
        {/each}
      </div>
    </fieldset>

    <div class="max-w-sm min-w-60 flex-1">
      <div class="flex items-center justify-between gap-3">
        <label for="reduce-transparency" class="text-sm font-medium">Reduce transparency</label>
        <input
          id="reduce-transparency"
          type="checkbox"
          role="switch"
          class="switch"
          aria-describedby="reduce-transparency-help"
          checked={theme.transparency === 'reduced'}
          onchange={(event) =>
            theme.setTransparency(event.currentTarget.checked ? 'reduced' : 'system')}
        />
      </div>
      <p id="reduce-transparency-help" class="mt-1 text-sm text-soft">
        Uses solid surfaces instead of glass. JKU Hub also does this when your system asks for it
        and the browser passes that on.
      </p>
    </div>
  </div>
</section>

{#if resource.error}
  <div class="mb-3">
    <ErrorNotice
      title={data ? 'Could not refresh.' : 'Could not load the settings.'}
      message={resource.error}
      note={data && resource.loadedAt
        ? `Showing settings from ${formatTime(resource.loadedAt)}.`
        : offline.active
          ? 'Settings are never kept for offline reading.'
          : ''}
      onretry={load}
      busy={resource.pending}
    />
  </div>
{/if}

{#if data}
  {@const n = data.notifications}
  <div class="grid items-start gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
    <div class="space-y-4">
      <!-- Calendar feed -------------------------------------------------------------------->
      <section aria-labelledby="feed" class="card">
        <div
          class="flex flex-wrap items-center justify-between gap-x-3 border-b border-line px-4 py-2.5"
        >
          <h2 id="feed" bind:this={feedHeading} tabindex="-1" class="font-semibold outline-none">
            Calendar feed
          </h2>
          {@render badge(onOff(data.feed.enabled))}
        </div>
        <div class="space-y-3 px-4 py-3">
          {#if feedNotice}
            <p class="flex gap-2 rounded-lg bg-accent-wash px-3 py-2 text-sm" aria-hidden="true">
              <span class="pt-0.5 text-accent"><Icon name="info" /></span>{feedNotice}
            </p>
          {/if}
          {#if data.feed.enabled}
            {#if link}
              <div class="space-y-1">
                <label for="feed-link" class="block text-sm font-medium">
                  Link for calendar apps
                </label>
                <div class="flex flex-wrap gap-2">
                  <input
                    id="feed-link"
                    bind:this={linkField}
                    type="text"
                    readonly
                    class="field min-w-0 flex-1 basis-60 font-mono text-[0.8rem]"
                    value={link}
                    aria-describedby="feed-secret"
                    autocomplete="off"
                    spellcheck="false"
                    onfocus={(event) => event.currentTarget.select()}
                  />
                  <button type="button" class="btn" onclick={copy}>
                    <Icon name="copy" />Copy<span class="sr-only"> the link</span>
                  </button>
                </div>
                <p role="status" class="text-sm">
                  {#if copyNote}
                    <span class={copyNote.ok ? 'text-accent' : 'text-warn'}>{copyNote.text}</span>
                  {/if}
                </p>
              </div>
            {:else}
              <ErrorNotice
                title="The link cannot be shown."
                message="JKU Hub sent a link this page does not trust"
                note="Create a new link to replace it."
              />
            {/if}
            <div class="flex flex-wrap gap-2">
              <button
                type="button"
                class="btn"
                aria-haspopup="dialog"
                disabled={feedBusy !== null}
                onclick={() => ask('rotate')}
              >
                <Icon name="sync" />Create a new link
              </button>
              <button
                type="button"
                class="btn"
                aria-haspopup="dialog"
                disabled={feedBusy !== null}
                onclick={() => ask('disable')}
              >
                <Icon name="ban" />Turn off
              </button>
            </div>
          {:else}
            <p>
              Off. Calendar apps on your phone or laptop can show your classes, exams, open Moodle
              deadlines, Zoom meetings and registration periods through a secret link.
            </p>
            {#if feedError && confirming === null}
              <ErrorNotice title="The feed is still off." message={feedError} />
            {/if}
            <button
              type="button"
              class="btn btn-primary"
              disabled={feedBusy !== null}
              onclick={rotate}
            >
              <Icon name="calendar" />{feedBusy === 'rotate'
                ? 'Creating…'
                : 'Turn on and create a link'}
            </button>
          {/if}
          <div id="feed-secret" class="space-y-1.5 text-sm text-soft">
            <p class="flex gap-2 rounded-lg bg-warn-wash px-3 py-2 text-ink">
              <span class="pt-0.5 text-warn"><Icon name="key" /></span>
              <span>
                <strong class="font-semibold">Anyone with the link can read your calendar.</strong>
                Calendar apps read it without logging in to JKU Hub, so share it with no one. If it got
                out, create a new link: the old one stops working at once.
              </span>
            </p>
            <p>
              On a phone it only works once the phone can reach this computer or a server running
              JKU Hub.
              {#if loopback}
                This link starts with {origin}, which only this computer can reach.
              {/if}
            </p>
          </div>
        </div>
      </section>

      <!-- Moodle course content ------------------------------------------------------------>
      <section aria-labelledby="moodle-content" class="card">
        {@render heading('moodle-content', 'Moodle course content', onOff(data.moodle_content))}
        <div class="space-y-2 px-4 py-3 text-sm">
          <p class="text-base">
            Lists the sections and materials of this term’s Moodle courses on the course pages.
          </p>
          <p class="flex gap-2 rounded-lg bg-sunken px-3 py-2">
            <span class="pt-0.5 text-warn"><Icon name="info" /></span>
            <span>
              Reading it probably updates your “last access to course” in Moodle, which lecturers
              can see. It never opens an activity.
            </span>
          </p>
          <p class="text-soft">
            Set in JKU Hub’s configuration: {@render config('JKU_HUB_MOODLE_CONTENT=true')} or
            {@render config('false')}, then restart JKU Hub.
          </p>
        </div>
      </section>
    </div>

    <div class="space-y-4">
      <!-- Notifications -------------------------------------------------------------------->
      <section aria-labelledby="notifications" class="card">
        {@render heading('notifications', 'Notifications', notificationState(n))}
        <div class="space-y-3 px-4 py-3">
          {#if n.configured}
            <dl class="grid grid-cols-[auto_minmax(0,1fr)] gap-x-4 gap-y-1.5">
              <dt class="text-faint">Sent to</dt>
              <dd class="wrap-anywhere">
                {#if target}
                  <span class="font-mono text-[0.85em]">{target.host}</span>
                  {#if target.topic}
                    <span class="text-faint">· topic</span>
                    <span class="font-mono text-[0.85em]">{target.topic}</span>
                  {/if}
                {:else}
                  <span class="text-faint">Unknown</span>
                {/if}
              </dd>
              <dt class="text-faint">Details</dt>
              <dd>
                {#if n.details}
                  On: messages name courses, grades and rooms.
                {:else}
                  Off: messages only say what kind of thing happened, never course names, grades or
                  rooms.
                {/if}
              </dd>
              <dt class="text-faint">Last sent</dt>
              <dd class="tabular-nums">
                {#if n.last_sent_at}
                  {formatDateTime(n.last_sent_at, clock.today)}
                  <span class="text-faint">({formatAgo(n.last_sent_at, clock.minute)})</span>
                {:else}
                  Nothing sent yet
                {/if}
              </dd>
              <dt class="text-faint">Last error</dt>
              <dd class={['wrap-anywhere', n.last_error && 'font-medium text-bad']}>
                {n.last_error ? sentence(n.last_error) : 'None'}
              </dd>
            </dl>
            {#if n.refused}
              <p class="flex gap-2 rounded-lg border border-bad bg-bad-wash px-3 py-2 text-sm">
                <span class="pt-0.5 text-bad"><Icon name="ban" /></span>
                <span class="wrap-anywhere">
                  <strong class="font-semibold">JKU Hub refuses to send there.</strong>
                  {sentence(n.refused)}
                </span>
              </p>
            {/if}
            <div class="space-y-2">
              <button type="button" class="btn" disabled={testBusy} onclick={sendTest}>
                <Icon name="bell" />{testBusy ? 'Sending…' : 'Send a test message'}
              </button>
              <div role="status">
                {#if testResult?.ok}
                  <p class="flex gap-2 text-sm text-accent">
                    <Icon name="check" />
                    Sent at {formatTime(testResult.at)}. It should arrive on your phone shortly.
                  </p>
                {/if}
              </div>
              {#if testResult && !testResult.ok}
                <ErrorNotice title={testResult.title} message={testResult.detail} />
              {/if}
            </div>
          {:else}
            <p>Off. Nothing is sent.</p>
          {/if}
          <div class="space-y-1 text-sm text-soft">
            <p>
              Push messages go to your own ntfy server. Set in JKU Hub’s configuration:
              {@render config('JKU_HUB_NTFY_URL')} is the target,
              {@render config('JKU_HUB_NTFY_DETAILS=true')} or {@render config('false')} switches details
              on or off. Restart JKU Hub after a change.
            </p>
          </div>
        </div>
      </section>

      <!-- Assistant ------------------------------------------------------------------------>
      <section aria-labelledby="assistant" class="card">
        {#if assistant.data}
          {@const a = assistant.data}
          {@const u = a.usage_month}
          {@render heading('assistant', 'Assistant', onOff(a.enabled))}
          <div class="space-y-3 px-4 py-3">
            {#if assistant.error}
              <ErrorNotice
                title="Could not refresh."
                message={assistant.error}
                onretry={loadAssistant}
                busy={assistant.pending}
              />
            {/if}
            <p>
              {a.enabled
                ? 'On: Claude answers questions on the Ask page.'
                : 'Off until an Anthropic API key is set.'}
            </p>
            <dl class="grid grid-cols-[auto_minmax(0,1fr)] gap-x-4 gap-y-1.5">
              <dt class="text-faint">Model</dt>
              <dd class="font-mono text-[0.85em] wrap-anywhere">{a.model}</dd>
              <dt class="text-faint">This month</dt>
              <dd class="tabular-nums">
                {numbers.format(u.answers)}
                {u.answers === 1 ? 'answer' : 'answers'}
              </dd>
              <dt class="text-faint">Tokens</dt>
              <dd class="tabular-nums">
                {numbers.format(u.input_tokens)} in · {numbers.format(u.output_tokens)} out
              </dd>
              <dt class="text-faint">Cache</dt>
              <dd class="tabular-nums">
                {numbers.format(u.cache_read_tokens)} read · {numbers.format(u.cache_write_tokens)} written
              </dd>
            </dl>
            <div class="space-y-1.5 text-sm">
              <p class="text-soft">
                Set the key on the machine running JKU Hub (or in the server’s terminal):
              </p>
              {@render command('jku-hub set-anthropic-key')}
              <p class="text-soft">Remove it:</p>
              {@render command('jku-hub delete-anthropic-key')}
              <p class="text-soft">
                The model is set in JKU Hub’s configuration: {@render config('JKU_HUB_CHAT_MODEL')},
                then restart JKU Hub.
              </p>
            </div>
            <AssistantDataNote />
          </div>
        {:else}
          <div class="border-b border-line px-4 py-2.5">
            <h2 id="assistant" class="font-semibold">Assistant</h2>
          </div>
          {#if assistant.error}
            <div class="p-3">
              <ErrorNotice
                title="Could not load the assistant’s state."
                message={assistant.error}
                onretry={loadAssistant}
                busy={assistant.pending}
              />
            </div>
          {:else}
            <Skeleton lines={4} label="Loading the assistant’s state…" />
          {/if}
        {/if}
      </section>
    </div>
  </div>
{:else if resource.pending || !resource.error}
  <div class="grid gap-4 lg:grid-cols-2">
    <div class="card"><Skeleton lines={6} label="Loading the settings…" /></div>
    <div class="card"><Skeleton lines={6} /></div>
  </div>
{/if}

{#snippet confirmFooter()}
  {#if confirming === 'rotate'}
    <button type="button" class="btn btn-primary" disabled={feedBusy !== null} onclick={rotate}>
      <Icon name="sync" />{feedBusy === 'rotate' ? 'Creating…' : 'Create a new link'}
    </button>
  {:else}
    <button type="button" class="btn btn-primary" disabled={feedBusy !== null} onclick={disable}>
      <Icon name="ban" />{feedBusy === 'disable' ? 'Turning off…' : 'Turn off'}
    </button>
  {/if}
  <button type="button" class="btn" onclick={closeConfirm}>Cancel</button>
{/snippet}

<Dialog
  open={confirming !== null}
  title={confirming === 'rotate' ? 'Create a new link?' : 'Turn off the calendar feed?'}
  onclose={closeConfirm}
  footer={confirmFooter}
>
  <div class="space-y-2">
    {#if confirming === 'rotate'}
      <p>
        <strong class="font-semibold">The old link stops working at once.</strong>
        Calendar apps that use it get no more updates until you give them the new link.
      </p>
    {:else}
      <p>
        <strong class="font-semibold">The link stops working at once.</strong>
        Calendar apps that use it get no more updates. A link you create later is a new one; this one
        never works again.
      </p>
    {/if}
    {#if feedError}
      <ErrorNotice
        title={confirming === 'rotate' ? 'No new link.' : 'Still on.'}
        message={feedError}
      />
    {/if}
  </div>
</Dialog>

<style>
  .segment {
    display: inline-flex;
    align-items: center;
    gap: 0.35rem;
    min-height: 2rem;
    padding: 0.15rem 0.8rem;
    border-radius: 10px;
    color: var(--c-soft);
    font-size: 0.87rem;
    font-weight: 500;
    cursor: pointer;
    transition:
      background-color 160ms ease,
      color 160ms ease;

    &:hover {
      color: var(--c-ink);
    }

    &:has(:checked) {
      background: var(--c-card);
      box-shadow: 0 1px 3px rgb(0 0 0 / 14%);
      color: var(--c-ink);
    }

    &:has(:focus-visible) {
      outline: 2px solid var(--c-accent);
      outline-offset: 2px;
    }

    @media (pointer: coarse) {
      min-height: 2.6rem;
    }
  }

  /* 44px to tap; the ring marks the chosen one, the accent outline the focused one. */
  .swatch {
    display: grid;
    place-items: center;
    width: 2.75rem;
    height: 2.75rem;
    border-radius: 999px;
    cursor: pointer;

    &:has(:focus-visible) {
      outline: 2px solid var(--c-accent);
      outline-offset: -2px;
    }
  }

  .swatch-colour {
    width: 1.75rem;
    height: 1.75rem;
    border-radius: 999px;
    background: var(--accent-fill);
    transition: box-shadow 160ms ease;

    :checked + & {
      box-shadow:
        0 0 0 2px var(--c-page),
        0 0 0 4px var(--c-ink);
    }
  }

  .switch {
    appearance: none;
    flex: none;
    width: 2.75rem;
    height: 1.625rem;
    margin: 0;
    border-radius: 999px;
    background-color: var(--c-line-strong);
    background-image: radial-gradient(circle closest-side, #fff 92%, transparent);
    background-repeat: no-repeat;
    background-size: 1.375rem 1.375rem;
    background-position: 0.125rem center;
    transition:
      background-color 180ms ease,
      background-position 180ms ease;

    &:checked {
      background-color: var(--c-accent-fill);
      background-position: calc(100% - 0.125rem) center;
    }

    @media (forced-colors: active) {
      appearance: auto;
    }
  }
</style>
