<script lang="ts">
  import { resolve } from '$app/paths';
  import { onMount, untrack } from 'svelte';
  import { api } from '#lib/api/client.ts';
  import type { ChatStatus } from '#lib/api/types.ts';
  import { assistantOffReason } from '#lib/ask.ts';
  import ChatComposer from '#lib/components/ChatComposer.svelte';
  import ChatConversation from '#lib/components/ChatConversation.svelte';
  import ErrorNotice from '#lib/components/ErrorNotice.svelte';
  import Skeleton from '#lib/components/Skeleton.svelte';
  import { chat } from '#lib/state/chat.svelte.ts';
  import { composerFocus } from '#lib/state/composer-focus.svelte.ts';
  import { Resource } from '#lib/state/resource.svelte.ts';
  import type { PageProps } from './$types';

  let { data }: PageProps = $props();

  const id = $derived(data.id);
  const valid = $derived(Number.isInteger(id) && id > 0);
  const shown = $derived(chat.threadId === id);
  const notFound = $derived(!valid || chat.loadError?.status === 404);

  function load(): void {
    if (valid) void chat.load(id);
  }

  // The store keeps the thread whose answer is being written, e.g. one just asked from home.
  $effect(() => {
    void id;
    untrack(load);
  });

  // Asked on the home page: the focus moves on to this page's composer, whether the answer is
  // still being written or already ended.
  const autofocus = untrack(() => composerFocus.takeAskedFromHome() && chat.threadId === data.id);

  /** The thread's questions, the one being answered included. */
  const questions = $derived(
    shown
      ? chat.view.turns.filter((turn) => turn.role === 'user').length + (chat.view.pending ? 1 : 0)
      : 0,
  );
  /** The pinned composer's height: the conversation keeps that much room under its last line. */
  let composerHeight = $state(0);

  const status = new Resource<ChatStatus>();
  onMount(() => {
    void status.load((signal) => api.chatStatus(signal));
    return () => status.cancel();
  });
</script>

<svelte:head>
  <title>{shown && chat.view.title ? chat.view.title : 'Chat'} · JKU Hub</title>
</svelte:head>

<div
  class="relative flex min-h-0 flex-1 flex-col px-4 lg:px-8"
  style:--composer-space="{composerHeight}px"
>
  {#if notFound}
    <div class="mx-auto w-full max-w-[760px] pt-20">
      <h1 class="text-xl font-semibold">This conversation no longer exists</h1>
      <p class="mt-1 text-soft">
        It was deleted, or the link is wrong.
        <a class="link" href={resolve('/(app)')}>Start a new chat</a>
      </p>
    </div>
  {:else}
    <!-- The height of the shell's top-right buttons; the title never reaches them. -->
    <div class="title-row">
      <div class="title glass">
        <h1 class="truncate">{shown ? chat.view.title : 'Chat'}</h1>
        {#if questions > 0}
          <span class="count">{questions === 1 ? '1 question' : `${questions} questions`}</span>
        {/if}
      </div>
    </div>
    {#if chat.loadError && !shown}
      <div class="mx-auto w-full max-w-[760px] py-4">
        <ErrorNotice
          title="Could not open this conversation."
          message={chat.loadError.message}
          onretry={load}
        />
      </div>
    {:else if shown}
      <ChatConversation />
    {:else}
      <div class="mx-auto w-full max-w-[760px] flex-1 pt-4">
        <Skeleton lines={4} label="Loading the conversation…" />
      </div>
    {/if}
    <div class="dock" bind:clientHeight={composerHeight}>
      <ChatComposer
        {autofocus}
        variant="pill"
        streaming={chat.streaming}
        onsend={(question: string) => shown && chat.ask(question)}
        onstop={() => chat.stop()}
        disabledReason={assistantOffReason(status.data)}
      />
    </div>
  {/if}
</div>

<style>
  .title-row {
    display: flex;
    flex-shrink: 0;
    align-items: center;
    height: 60px;
    /* Below 64rem the shell's buttons sit at the top right: the title keeps left of them. */
    padding-right: 7.5rem;
  }

  @media (min-width: 64rem) {
    .title-row {
      justify-content: center;
      padding-right: 0;
    }
  }

  .title {
    display: flex;
    align-items: baseline;
    gap: 0.5rem;
    min-width: 0;
    max-width: 28rem;
    padding: 0.5rem 1rem;
    border-radius: 9999px;
  }

  .title h1 {
    min-width: 0;
    font-size: 0.9375rem;
    font-weight: 600;
  }

  .count {
    flex-shrink: 0;
    font-size: 0.8125rem;
    color: var(--c-soft);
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
</style>
