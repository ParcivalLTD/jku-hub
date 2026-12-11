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

  const status = new Resource<ChatStatus>();
  onMount(() => {
    void status.load((signal) => api.chatStatus(signal));
    return () => status.cancel();
  });
</script>

<svelte:head>
  <title>{shown && chat.view.title ? chat.view.title : 'Chat'} · JKU Hub</title>
</svelte:head>

<div class="flex min-h-0 flex-1 flex-col px-4 pt-3 pb-3 lg:px-8">
  {#if notFound}
    <div class="mx-auto w-full max-w-3xl py-8">
      <h1 class="text-xl font-semibold">This conversation no longer exists</h1>
      <p class="mt-1 text-soft">
        It was deleted, or the link is wrong.
        <a class="link" href={resolve('/(app)')}>Start a new chat</a>
      </p>
    </div>
  {:else}
    <h1 class="mx-auto w-full max-w-3xl truncate font-semibold">
      {shown ? chat.view.title : 'Chat'}
    </h1>
    {#if chat.loadError && !shown}
      <div class="mx-auto w-full max-w-3xl py-4">
        <ErrorNotice
          title="Could not open this conversation."
          message={chat.loadError.message}
          onretry={load}
        />
      </div>
    {:else if shown}
      <ChatConversation />
    {:else}
      <div class="mx-auto w-full max-w-3xl flex-1">
        <Skeleton lines={4} label="Loading the conversation…" />
      </div>
    {/if}
    <div class="pt-2">
      <ChatComposer
        {autofocus}
        streaming={chat.streaming}
        onsend={(question: string) => shown && chat.ask(question)}
        onstop={() => chat.stop()}
        disabledReason={assistantOffReason(status.data)}
      />
    </div>
  {/if}
</div>
