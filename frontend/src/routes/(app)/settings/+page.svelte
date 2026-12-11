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
      'capsule',
      state.level === 'off' && 'capsule-neutral',
      state.level === 'good' && 'capsule-accent',
      state.level === 'warn' && 'capsule-warn',
      state.level === 'bad' && 'capsule-bad',
    ]}
  >
    <Icon name={LEVEL_ICON[state.level]} />{state.text}
  </span>
{/snippet}

{#snippet heading(id: string, title: string)}
  <h2 {id} class="section-label mb-2">{title}</h2>
{/snippet}

<!-- The first row of a group: the section's state, as a term and its value. -->
{#snippet status(state: SettingState)}
  <dt>Status</dt>
  <dd class="ml-auto">{@render badge(state)}</dd>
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

<div class="mb-6">
  <h1 class="large-title">Settings</h1>
  <p class="text-[0.9375rem] text-soft">
    Everything here is off until it is switched on, and none of it sends anything to JKU.
  </p>
</div>

<p role="status" class="sr-only">{feedNotice}</p>

<!-- Appearance: kept in this browser, so it is there even when the settings cannot load. ---->
<section aria-labelledby="appearance" class="mb-6">
  <h2 id="appearance" class="section-label mb-2">Appearance</h2>
  <div class="card grouped">
    <!-- A legend inside a flex fieldset is drawn in its border, so the visible label is a span
         and the legend only names the group. -->
    <fieldset class="grouped-row flex-wrap justify-between">
      <legend class="sr-only">Theme</legend>
      <span aria-hidden="true">Theme</span>
      <div class="glass segmented">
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

    <fieldset class="grouped-row flex-wrap justify-between">
      <legend class="sr-only">Accent colour</legend>
      <span aria-hidden="true">Accent colour</span>
      <div class="flex flex-wrap gap-0.5">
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

    <div class="grouped-row justify-between">
      <label for="reduce-transparency" class="text-base">Reduce transparency</label>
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
  </div>
  <p id="reduce-transparency-help" class="mt-1.5 px-4 text-[0.8125rem] text-soft">
    Uses solid surfaces instead of glass. JKU Hub also does this when your system asks for it and
    the browser passes that on.
  </p>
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
  <div class="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
    <div class="space-y-6">
      <!-- Calendar feed -------------------------------------------------------------------->
      <section aria-labelledby="feed">
        <h2 id="feed" bind:this={feedHeading} tabindex="-1" class="section-label mb-2 outline-none">
          Calendar feed
        </h2>
        {#if feedNotice}
          <p class="notice notice-accent mb-2" aria-hidden="true">
            <span class="notice-icon"><Icon name="info" /></span>{feedNotice}
          </p>
        {/if}
        <div class="card grouped">
          <dl class="grouped-row">
            {@render status(onOff(data.feed.enabled))}
          </dl>
          {#if data.feed.enabled}
            {#if link}
              <div class="grouped-row flex-col items-stretch gap-0">
                <label for="feed-link">Link for calendar apps</label>
                <div class="mt-1.5 flex flex-wrap gap-2">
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
                <p role="status" class="text-[0.8125rem]">
                  {#if copyNote}
                    <span class={['mt-1 block', copyNote.ok ? 'text-accent' : 'text-warn']}>
                      {copyNote.text}
                    </span>
                  {/if}
                </p>
              </div>
            {:else}
              <div class="grouped-row flex-col items-stretch">
                <ErrorNotice
                  title="The link cannot be shown."
                  message="JKU Hub sent a link this page does not trust"
                  note="Create a new link to replace it."
                />
              </div>
            {/if}
            <button
              type="button"
              class="grouped-row action text-accent"
              aria-haspopup="dialog"
              disabled={feedBusy !== null}
              onclick={() => ask('rotate')}
            >
              <Icon name="sync" />Create a new link
            </button>
            <button
              type="button"
              class="grouped-row action text-bad"
              aria-haspopup="dialog"
              disabled={feedBusy !== null}
              onclick={() => ask('disable')}
            >
              <Icon name="ban" />Turn off
            </button>
          {:else}
            {#if feedError && confirming === null}
              <div class="grouped-row flex-col items-stretch">
                <ErrorNotice title="The feed is still off." message={feedError} />
              </div>
            {/if}
            <button
              type="button"
              class="grouped-row action font-semibold text-accent"
              disabled={feedBusy !== null}
              onclick={rotate}
            >
              <Icon name="calendar" />{feedBusy === 'rotate'
                ? 'Creating…'
                : 'Turn on and create a link'}
            </button>
          {/if}
        </div>
        {#if !data.feed.enabled}
          <p class="footnote mt-1.5">
            Off. Calendar apps on your phone or laptop can show your classes, exams, open Moodle
            deadlines, Zoom meetings and registration periods through a secret link.
          </p>
        {/if}
        <div id="feed-secret" class="mt-2 space-y-1.5">
          <p class="notice notice-warn">
            <span class="notice-icon"><Icon name="key" /></span>
            <span>
              <strong class="font-semibold">Anyone with the link can read your calendar.</strong>
              Calendar apps read it without logging in to JKU Hub, so share it with no one. If it got
              out, create a new link: the old one stops working at once.
            </span>
          </p>
          <p class="footnote">
            On a phone it only works once the phone can reach this computer or a server running JKU
            Hub.
            {#if loopback}
              This link starts with {origin}, which only this computer can reach.
            {/if}
          </p>
        </div>
      </section>

      <!-- Moodle course content ------------------------------------------------------------>
      <section aria-labelledby="moodle-content">
        {@render heading('moodle-content', 'Moodle course content')}
        <dl class="card grouped">
          <div class="grouped-row">
            {@render status(onOff(data.moodle_content))}
          </div>
        </dl>
        <div class="mt-1.5 space-y-2">
          <p class="footnote">
            Lists the sections and materials of this term’s Moodle courses on the course pages.
          </p>
          <p class="notice notice-warn">
            <span class="notice-icon"><Icon name="info" /></span>
            <span>
              Reading it probably updates your “last access to course” in Moodle, which lecturers
              can see. It never opens an activity.
            </span>
          </p>
          <p class="footnote">
            Set in JKU Hub’s configuration: {@render config('JKU_HUB_MOODLE_CONTENT=true')} or
            {@render config('false')}, then restart JKU Hub.
          </p>
        </div>
      </section>
    </div>

    <div class="space-y-6">
      <!-- Notifications -------------------------------------------------------------------->
      <section aria-labelledby="notifications">
        {@render heading('notifications', 'Notifications')}
        <dl class="card grouped">
          <div class="grouped-row">
            {@render status(notificationState(n))}
          </div>
          {#if n.configured}
            <div class="grouped-row flex-wrap justify-between gap-x-4 gap-y-0.5">
              <dt>Sent to</dt>
              <dd class="min-w-0 text-right wrap-anywhere text-soft">
                {#if target}
                  <span class="font-mono text-[0.85em]">{target.host}</span>
                  {#if target.topic}
                    <span>· topic</span>
                    <span class="font-mono text-[0.85em]">{target.topic}</span>
                  {/if}
                {:else}
                  Unknown
                {/if}
              </dd>
            </div>
            <div class="grouped-row flex-col items-start gap-0.5">
              <dt>Details</dt>
              <dd class="text-[0.8125rem] text-soft">
                {#if n.details}
                  On: messages name courses, grades and rooms.
                {:else}
                  Off: messages only say what kind of thing happened, never course names, grades or
                  rooms.
                {/if}
              </dd>
            </div>
            <div class="grouped-row flex-wrap justify-between gap-x-4 gap-y-0.5">
              <dt>Last sent</dt>
              <dd class="min-w-0 text-right text-soft tabular-nums">
                {#if n.last_sent_at}
                  {formatDateTime(n.last_sent_at, clock.today)}
                  <span>({formatAgo(n.last_sent_at, clock.minute)})</span>
                {:else}
                  Nothing sent yet
                {/if}
              </dd>
            </div>
            <div class="grouped-row flex-wrap justify-between gap-x-4 gap-y-0.5">
              <dt>Last error</dt>
              <dd
                class={[
                  'min-w-0 text-right wrap-anywhere',
                  n.last_error ? 'font-medium text-bad' : 'text-soft',
                ]}
              >
                {n.last_error ? sentence(n.last_error) : 'None'}
              </dd>
            </div>
          {/if}
        </dl>
        {#if n.configured}
          {#if n.refused}
            <p class="notice notice-bad mt-2">
              <span class="notice-icon"><Icon name="ban" /></span>
              <span class="wrap-anywhere">
                <strong class="font-semibold">JKU Hub refuses to send there.</strong>
                {sentence(n.refused)}
              </span>
            </p>
          {/if}
          <div class="card grouped mt-3">
            <button
              type="button"
              class="grouped-row action text-accent"
              disabled={testBusy}
              onclick={sendTest}
            >
              <Icon name="bell" />{testBusy ? 'Sending…' : 'Send a test message'}
            </button>
          </div>
          <div role="status" class="px-4">
            {#if testResult?.ok}
              <p class="mt-1.5 flex gap-2 text-[0.8125rem] text-accent">
                <Icon name="check" />
                Sent at {formatTime(testResult.at)}. It should arrive on your phone shortly.
              </p>
            {/if}
          </div>
          {#if testResult && !testResult.ok}
            <div class="mt-2">
              <ErrorNotice title={testResult.title} message={testResult.detail} />
            </div>
          {/if}
        {/if}
        <div class="footnote mt-1.5 space-y-1.5">
          {#if !n.configured}
            <p>Off. Nothing is sent.</p>
          {/if}
          <p>
            Push messages go to your own ntfy server. Set in JKU Hub’s configuration:
            {@render config('JKU_HUB_NTFY_URL')} is the target,
            {@render config('JKU_HUB_NTFY_DETAILS=true')} or {@render config('false')} switches details
            on or off. Restart JKU Hub after a change.
          </p>
        </div>
      </section>

      <!-- Assistant ------------------------------------------------------------------------>
      <section aria-labelledby="assistant">
        <h2 id="assistant" class="section-label mb-2">Assistant</h2>
        {#if assistant.data}
          {@const a = assistant.data}
          {@const u = a.usage_month}
          {#if assistant.error}
            <div class="mb-2">
              <ErrorNotice
                title="Could not refresh."
                message={assistant.error}
                onretry={loadAssistant}
                busy={assistant.pending}
              />
            </div>
          {/if}
          <dl class="card grouped">
            <div class="grouped-row">
              {@render status(onOff(a.enabled))}
            </div>
            <div class="grouped-row flex-wrap justify-between gap-x-4 gap-y-0.5">
              <dt>Model</dt>
              <dd class="min-w-0 text-right font-mono text-[0.85em] wrap-anywhere text-soft">
                {a.model}
              </dd>
            </div>
            <div class="grouped-row flex-wrap justify-between gap-x-4 gap-y-0.5">
              <dt>This month</dt>
              <dd class="min-w-0 text-right text-soft tabular-nums">
                {numbers.format(u.answers)}
                {u.answers === 1 ? 'answer' : 'answers'}
              </dd>
            </div>
            <div class="grouped-row flex-wrap justify-between gap-x-4 gap-y-0.5">
              <dt>Tokens</dt>
              <dd class="min-w-0 text-right text-soft tabular-nums">
                {numbers.format(u.input_tokens)} in · {numbers.format(u.output_tokens)} out
              </dd>
            </div>
            <div class="grouped-row flex-wrap justify-between gap-x-4 gap-y-0.5">
              <dt>Cache</dt>
              <dd class="min-w-0 text-right text-soft tabular-nums">
                {numbers.format(u.cache_read_tokens)} read · {numbers.format(u.cache_write_tokens)} written
              </dd>
            </div>
          </dl>
          <div class="footnote mt-1.5 space-y-1.5">
            <p>
              {a.enabled
                ? 'On: Claude answers questions on the Ask page.'
                : 'Off until an Anthropic API key is set.'}
            </p>
            <p>Set the key on the machine running JKU Hub (or in the server’s terminal):</p>
            {@render command('jku-hub set-anthropic-key')}
            <p>Remove it:</p>
            {@render command('jku-hub delete-anthropic-key')}
            <p>
              The model is set in JKU Hub’s configuration: {@render config('JKU_HUB_CHAT_MODEL')},
              then restart JKU Hub.
            </p>
          </div>
          <div class="card mt-3 px-4 py-3">
            <AssistantDataNote />
          </div>
        {:else if assistant.error}
          <div>
            <ErrorNotice
              title="Could not load the assistant’s state."
              message={assistant.error}
              onretry={loadAssistant}
              busy={assistant.pending}
            />
          </div>
        {:else}
          <div class="card"><Skeleton lines={4} label="Loading the assistant’s state…" /></div>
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
  /* Explanatory text under a group, in line with the rows' text. */
  .footnote {
    padding-inline: 1rem;
    font-size: 0.8125rem;
    color: var(--c-soft);
  }

  /* A row that is a button, in Settings' style: the label in the action's colour. */
  .action:disabled {
    opacity: 0.6;
    cursor: not-allowed;

    &:hover {
      background: none;
    }
  }

  .segment {
    gap: 0.35rem;
    cursor: pointer;

    @media (pointer: coarse) {
      min-height: 2.75rem;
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
