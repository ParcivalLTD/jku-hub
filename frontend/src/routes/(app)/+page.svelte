<script lang="ts">
  import { goto } from '$app/navigation';
  import { resolve } from '$app/paths';
  import { onMount } from 'svelte';
  import { MediaQuery } from 'svelte/reactivity';
  import { api } from '#lib/api/client.ts';
  import type { ChatStatus } from '#lib/api/types.ts';
  import {
    assistantOffReason,
    dueQuestion,
    glance,
    greeting,
    longDate,
    newsQuestion,
    nextClassQuestion,
    SUGGESTIONS,
  } from '#lib/ask.ts';
  import AssistantDataNote from '#lib/components/AssistantDataNote.svelte';
  import ChatComposer from '#lib/components/ChatComposer.svelte';
  import ChatConversation from '#lib/components/ChatConversation.svelte';
  import Icon, { type IconName } from '#lib/components/Icon.svelte';
  import { nowAndNext, roomName, statusLabel } from '#lib/events.ts';
  import { chat } from '#lib/state/chat.svelte.ts';
  import { composerFocus } from '#lib/state/composer-focus.svelte.ts';
  import { clock } from '#lib/state/clock.svelte.ts';
  import { Resource } from '#lib/state/resource.svelte.ts';
  import { today, todayNews } from '#lib/state/today.svelte.ts';
  import {
    dateKey,
    formatDateTime,
    formatRelativeDay,
    formatTime,
    formatTimeRange,
  } from '#lib/time.ts';

  // -- glance: the same GET /api/today as the Today page; the visit is only recorded there ---
  const data = $derived(today.resource.data);
  /** A phone: the glance widgets go above the suggestions, in the DOM too, for the focus order. */
  const narrow = new MediaQuery('width < 40rem');
  const view = $derived(data ? glance(data, clock.minute, todayNews.view?.news ?? null) : null);
  const next = $derived(data ? nowAndNext(data.today, data.next_event, clock.now) : null);
  const nextEvent = $derived(next ? (next.running[0] ?? next.next) : null);
  const running = $derived((next?.running.length ?? 0) > 0);

  /** A glance card; pressing it asks Claude about what it shows. */
  interface Widget {
    key: string;
    label: string;
    icon: IconName;
    /** The big figure, e.g. the time of the next class. */
    value: string | null;
    lines: string[];
    meta: string | null;
    /** Something to notice, e.g. a moved class or a deadline due today. */
    badge: string | null;
    question: string;
  }

  const widgets = $derived.by((): Widget[] => {
    if (!view) return [];
    const event = nextEvent;
    const first = view.due.first[0];
    return [
      {
        key: 'class',
        label: running ? 'Now' : 'Next class',
        icon: 'calendar',
        value: event ? formatTime(event.start) : null,
        lines: [event ? event.title : 'No upcoming class known.'],
        meta: event
          ? [
              formatRelativeDay(dateKey(event.start), clock.today),
              formatTimeRange(event.start, event.end),
              roomName(event),
            ]
              .filter(Boolean)
              .join(' · ')
          : null,
        badge: event ? statusLabel(event) || null : null,
        question: nextClassQuestion(event, running),
      },
      {
        key: 'due',
        label: 'Due in 72 hours',
        icon: 'clock',
        value: view.due.count > 0 ? String(view.due.count) : null,
        lines:
          view.due.count > 0 ? view.due.first.slice(0, 2).map((d) => d.title) : ['Nothing due'],
        meta: first ? `Next: ${formatDateTime(first.due, clock.today)}` : null,
        badge: first && dateKey(first.due) === clock.today ? 'Due today' : null,
        question: dueQuestion(view.due),
      },
      {
        key: 'news',
        label: 'New',
        icon: 'bell',
        value: view.news > 0 ? String(view.news) : null,
        lines: [view.news === 0 ? 'Nothing new' : view.news === 1 ? 'New item' : 'New items'],
        meta: 'Since your last visit to Today',
        badge: null,
        question: newsQuestion(view.news),
      },
    ];
  });

  // -- the assistant's state -----------------------------------------------------------------
  const status = new Resource<ChatStatus>();
  const loadStatus = (): Promise<unknown> => status.load((signal) => api.chatStatus(signal));
  const noKey = $derived(status.data?.enabled === false);

  /** A new chat that is not saved yet: its question, or the error that kept it from being. */
  const unsaved = $derived(
    chat.threadId === null && (chat.view.pending !== null || chat.view.turns.length > 0),
  );
  /** The thread is saved and the page is on its way to it: the conversation stays until then. */
  let leaving = $state(false);
  const asking = $derived(unsaved || leaving);
  /** The pinned composer's height: the conversation keeps that much room under its last line. */
  let composerHeight = $state(0);

  function ask(question: string): boolean {
    if (chat.streaming) return false;
    chat.clear();
    composerFocus.askedFromHome();
    if (chat.ask(question)) return true;
    composerFocus.forgetAskedFromHome();
    return false;
  }

  onMount(() => {
    void today.load();
    void loadStatus();
    // The answer keeps streaming in the store; the thread's page picks it up.
    const unsubscribe = chat.onThread((id) => {
      leaving = true;
      void goto(resolve('/(app)/chat/[id]', { id: String(id) }), {
        // Kit 3's form of keepFocus and noScroll.
        replace: false,
        reset: false,
      }).finally(() => (leaving = false));
    });
    return () => {
      unsubscribe();
      status.cancel();
    };
  });
</script>

{#snippet glanceSection()}
  <!-- Glance: each card asks about what it shows ------------------------------------>
  <section class="glance" aria-label="At a glance">
    {#if view}
      <ul class="widgets">
        {#each widgets as widget (widget.key)}
          <li class="flex">
            {#if noKey}
              <div class="widget card block w-full text-left text-ink">
                {@render widgetBody(widget)}
              </div>
            {:else}
              <button
                type="button"
                class="widget card block w-full text-left text-ink disabled:cursor-not-allowed"
                aria-label="{widget.label}. Ask Claude: {widget.question}"
                aria-describedby="glance-{widget.key}"
                disabled={chat.streaming}
                onclick={() => ask(widget.question)}
              >
                {@render widgetBody(widget)}
              </button>
            {/if}
          </li>
        {/each}
      </ul>
    {:else if today.resource.error}
      <p class="flex flex-wrap items-center gap-2 text-sm text-bad" role="alert">
        <Icon name="alert" />Could not load today’s overview. {today.resource.error}
        <button type="button" class="btn btn-quiet px-1.5 py-0.5" onclick={() => today.load()}>
          Try again
        </button>
      </p>
    {:else}
      <div class="widgets" role="status">
        <span class="sr-only">Loading today’s overview…</span>
        {#each [0, 1, 2] as i (i)}
          <div class="card h-32 animate-pulse rounded-3xl bg-sunken"></div>
        {/each}
      </div>
    {/if}
  </section>
{/snippet}

<svelte:head><title>Ask · JKU Hub</title></svelte:head>

{#snippet widgetBody(widget: Widget)}
  <span class="eyebrow">
    <Icon name={widget.icon} size="14px" />{widget.label}
  </span>
  <span id="glance-{widget.key}" class="mt-2 block">
    {#if widget.value}<span class="value">{widget.value}</span>{/if}
    {#each widget.lines as line, i (i)}
      <span class="line">{line}</span>
    {/each}
    {#if widget.meta || widget.badge}
      <span class="mt-1.5 flex flex-wrap items-center gap-x-2 gap-y-1">
        {#if widget.badge}<span class="capsule capsule-warn">{widget.badge}</span>{/if}
        {#if widget.meta}<span class="meta">{widget.meta}</span>{/if}
      </span>
    {/if}
  </span>
{/snippet}

<div
  class={[
    'relative flex min-h-0 flex-1 flex-col px-4 lg:px-8',
    asking ? 'pt-[60px]' : 'overflow-y-auto',
  ]}
  style:--composer-space="{composerHeight}px"
>
  {#if asking}
    <ChatConversation />
  {:else}
    <header class="column head">
      <p class="date">{longDate(clock.today)}</p>
      <h1 class="greeting">{greeting(clock.minute)}</h1>
    </header>
  {/if}

  <div class={asking ? 'dock' : 'column mt-6'} bind:clientHeight={composerHeight}>
    <ChatComposer
      variant={asking ? 'pill' : 'hero'}
      streaming={chat.streaming}
      onsend={ask}
      onstop={() => chat.stop()}
      disabledReason={assistantOffReason(status.data)}
    />
  </div>

  {#if !asking}
    <div class="column rest flex flex-col gap-7">
      {#if narrow.current}{@render glanceSection()}{/if}

      <!-- Suggestions or setup -------------------------------------------------------->
      {#if noKey}
        <section aria-labelledby="setup" class="card space-y-3 rounded-3xl px-5 py-4">
          <h2 id="setup" class="font-semibold">Turn on the assistant</h2>
          <p>
            Run <code class="rounded bg-sunken px-1 font-mono text-[0.85em]">
              jku-hub set-anthropic-key
            </code>
            on this machine, or in the server’s terminal for a server install. It asks for an Anthropic
            API key and keeps it on the machine.
          </p>
          <AssistantDataNote />
        </section>
      {:else}
        {#if status.error}
          <p class="flex flex-wrap items-center gap-2 text-sm text-bad" role="alert">
            <Icon name="alert" />Could not check the assistant. {status.error}
            <button type="button" class="btn btn-quiet px-1.5 py-0.5" onclick={loadStatus}>
              Try again
            </button>
          </p>
        {/if}
        <section aria-label="Suggestions">
          <ul class="chips flex flex-wrap gap-2">
            {#each SUGGESTIONS as suggestion (suggestion)}
              <li>
                <button
                  type="button"
                  class="chip glass"
                  disabled={chat.streaming}
                  onclick={() => ask(suggestion)}
                >
                  {suggestion}
                </button>
              </li>
            {/each}
          </ul>
        </section>
      {/if}

      {#if !narrow.current}{@render glanceSection()}{/if}
    </div>
  {/if}
</div>

<style>
  .column {
    width: 100%;
    max-width: 720px;
    margin-inline: auto;
  }

  /* Clear of the shell's buttons in the top-right corner. */
  .head {
    padding-top: max(4.5rem, 11vh);
  }

  .rest {
    padding-top: 1.25rem;
    padding-bottom: calc(var(--tabbar-space) + 2rem);
  }

  .date {
    font-size: 0.875rem;
    font-weight: 600;
    letter-spacing: 0.04em;
    text-transform: uppercase;
    color: var(--c-soft);
  }

  .greeting {
    margin-top: 0.25rem;
    font-size: 2.125rem;
    font-weight: 700;
    line-height: 1.15;
    letter-spacing: -0.02em;
  }

  @media (min-width: 40rem) {
    .greeting {
      font-size: 2.75rem;
    }
  }

  /* Pinned over the bottom of the conversation, above the tab bar on phones. */
  .dock {
    position: absolute;
    right: 1rem;
    bottom: calc(var(--tabbar-space) + 16px);
    left: 1rem;
    z-index: 5;
    pointer-events: none;
  }

  .dock > :global(*) {
    pointer-events: auto;
  }

  @media (min-width: 64rem) {
    .dock {
      right: 2rem;
      left: 2rem;
    }
  }

  .chip {
    display: inline-flex;
    align-items: center;
    min-height: 2.5rem;
    padding: 0 1rem;
    border-radius: 9999px;
    font-size: 0.9375rem;
    font-weight: 500;
    color: var(--c-ink);
  }

  .chip:disabled {
    opacity: 0.6;
    cursor: not-allowed;
  }

  @media (pointer: coarse) {
    .chip {
      min-height: 2.75rem;
    }
  }

  /* A phone: the glance widgets come first (see `narrow`), and the suggestions are one row that
     scrolls sideways, fading out at the right edge. */
  @media (width < 40rem) {
    .chips {
      flex-wrap: nowrap;
      /* To the screen's edges, with room for the chips' shadow and the fade. */
      margin: -0.375rem -1rem;
      padding: 0.375rem 2.5rem 0.375rem 1rem;
      overflow-x: auto;
      scroll-snap-type: x mandatory;
      /* Keyboard focus scrolls a chip clear of the fade. */
      scroll-padding-inline: 1rem 2.5rem;
      scrollbar-width: none;
      mask-image: linear-gradient(to right, #000 calc(100% - 2.5rem), transparent);
    }

    .chips::-webkit-scrollbar {
      display: none;
    }

    .chips > li {
      flex: none;
      scroll-snap-align: start;
    }

    .chip {
      min-height: 2.75rem;
      white-space: nowrap;
    }
  }

  .widgets {
    display: grid;
    grid-template-columns: 1fr;
    gap: 0.75rem;
  }

  @media (min-width: 26rem) {
    .widgets {
      grid-template-columns: 1fr 1fr;
    }

    .widgets > :first-child {
      grid-column: span 2;
    }
  }

  @media (min-width: 40rem) {
    .widgets {
      grid-template-columns: repeat(3, 1fr);
    }

    .widgets > :first-child {
      grid-column: auto;
    }
  }

  .value {
    display: block;
    font-size: 1.75rem;
    font-weight: 700;
    line-height: 1.15;
    letter-spacing: -0.01em;
    font-variant-numeric: tabular-nums;
  }

  .line {
    display: block;
    margin-top: 0.125rem;
    overflow: hidden;
    font-size: 0.9375rem;
    font-weight: 500;
    line-height: 1.35;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .meta {
    font-size: 0.8125rem;
    color: var(--c-soft);
  }
</style>
