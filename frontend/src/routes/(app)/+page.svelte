<script lang="ts">
  import { goto } from '$app/navigation';
  import { resolve } from '$app/paths';
  import { onMount } from 'svelte';
  import { api } from '#lib/api/client.ts';
  import type { ChatStatus } from '#lib/api/types.ts';
  import { assistantOffReason, glance, greeting, SUGGESTIONS } from '#lib/ask.ts';
  import AssistantDataNote from '#lib/components/AssistantDataNote.svelte';
  import ChatComposer from '#lib/components/ChatComposer.svelte';
  import ChatConversation from '#lib/components/ChatConversation.svelte';
  import Icon from '#lib/components/Icon.svelte';
  import { nowAndNext } from '#lib/events.ts';
  import { chat } from '#lib/state/chat.svelte.ts';
  import { composerFocus } from '#lib/state/composer-focus.svelte.ts';
  import { clock } from '#lib/state/clock.svelte.ts';
  import { Resource } from '#lib/state/resource.svelte.ts';
  import { today, todayNews } from '#lib/state/today.svelte.ts';
  import { formatRelativeDay, formatTimeRange, dateKey, formatDateTime } from '#lib/time.ts';

  // -- glance: the same GET /api/today as the Today page; the visit is only recorded there ---
  const data = $derived(today.resource.data);
  const view = $derived(data ? glance(data, clock.minute, todayNews.view?.news ?? null) : null);
  const next = $derived(data ? nowAndNext(data.today, data.next_event, clock.now) : null);
  const nextEvent = $derived(next ? (next.running[0] ?? next.next) : null);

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

<svelte:head><title>Ask · JKU Hub</title></svelte:head>

<div class="flex min-h-0 flex-1 flex-col px-4 pt-3 pb-3 lg:px-8">
  {#if asking}
    <ChatConversation />
  {:else}
    <div class="relative min-h-0 flex-1 overflow-y-auto">
      <div class="mx-auto w-full max-w-3xl space-y-5 py-4 lg:py-8">
        <h1 class="text-2xl font-semibold">{greeting(clock.minute)}</h1>

        <!-- Glance ------------------------------------------------------------------------>
        <section aria-label="At a glance">
          {#if view}
            <div class="grid gap-3 sm:grid-cols-3">
              {#snippet nextBody()}
                {#if nextEvent}
                  <p class="mt-0.5 font-medium wrap-anywhere">{nextEvent.title}</p>
                  <p class="text-sm text-soft">
                    {formatRelativeDay(dateKey(nextEvent.start), clock.today)},
                    {formatTimeRange(nextEvent.start, nextEvent.end)}
                  </p>
                {:else}
                  <p class="mt-0.5 text-soft">No upcoming class known.</p>
                {/if}
              {/snippet}
              <a
                href={resolve('/(app)/today')}
                class="card block px-4 py-3 hover:border-line-strong"
              >
                <p class="text-sm font-semibold text-accent">
                  {next?.running.length ? 'Now' : 'Next class'}
                </p>
                {@render nextBody()}
              </a>

              {#snippet dueBody()}
                <p class="mt-0.5 font-medium">
                  {view.due.count === 0 ? 'Nothing due' : `${view.due.count} due in 72 hours`}
                </p>
                <ul class="text-sm text-soft">
                  {#each view.due.first as deadline (deadline.id)}
                    <li class="truncate">
                      {deadline.title} · {formatDateTime(deadline.due, clock.today)}
                    </li>
                  {/each}
                </ul>
              {/snippet}
              <a
                href={resolve('/(app)/deadlines')}
                class="card block px-4 py-3 hover:border-line-strong"
              >
                <p class="text-sm font-semibold text-accent">Due soon</p>
                {@render dueBody()}
              </a>

              {#snippet newsBody()}
                <p class="mt-0.5 font-medium">
                  {view.news === 0 ? 'Nothing new' : `${view.news} new`}
                </p>
                <p class="text-sm text-soft">since your last visit to Today</p>
              {/snippet}
              <a
                href={resolve('/(app)/today')}
                class="card block px-4 py-3 hover:border-line-strong"
              >
                <p class="text-sm font-semibold text-accent">New</p>
                {@render newsBody()}
              </a>
            </div>
          {:else if today.resource.error}
            <p class="flex flex-wrap items-center gap-2 text-sm text-bad" role="alert">
              <Icon name="alert" />Could not load today’s overview. {today.resource.error}
              <button
                type="button"
                class="btn btn-quiet px-1.5 py-0.5"
                onclick={() => today.load()}
              >
                Try again
              </button>
            </p>
          {:else}
            <div class="grid gap-3 sm:grid-cols-3" role="status">
              <span class="sr-only">Loading today’s overview…</span>
              {#each [0, 1, 2] as i (i)}
                <div class="card h-22 animate-pulse bg-sunken"></div>
              {/each}
            </div>
          {/if}
        </section>

        <!-- Suggestions or setup -------------------------------------------------------->
        {#if noKey}
          <section aria-labelledby="setup" class="card space-y-3 px-4 py-3">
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
            <ul class="flex flex-wrap gap-2">
              {#each SUGGESTIONS as suggestion (suggestion)}
                <li>
                  <button
                    type="button"
                    class="btn rounded-full"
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
      </div>
    </div>
  {/if}

  <div class="pt-2">
    <ChatComposer
      streaming={chat.streaming}
      onsend={ask}
      onstop={() => chat.stop()}
      disabledReason={assistantOffReason(status.data)}
    />
  </div>
</div>
