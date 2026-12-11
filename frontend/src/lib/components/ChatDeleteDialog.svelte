<script lang="ts">
  import { goto } from '$app/navigation';
  import { resolve } from '$app/paths';
  import { page } from '$app/state';
  import { errorMessage } from '#lib/api/client.ts';
  import type { ChatThreadInfo } from '#lib/api/types.ts';
  import { chat, chatThreads } from '#lib/state/chat.svelte.ts';
  import { composerFocus } from '#lib/state/composer-focus.svelte.ts';
  import Dialog from './Dialog.svelte';
  import ErrorNotice from './ErrorNotice.svelte';
  import Icon from './Icon.svelte';
  import { titleOf } from './shell.ts';

  interface Props {
    /** The chat to delete once confirmed, or null. */
    thread: ChatThreadInfo | null;
    onclose: () => void;
  }
  let { thread, onclose }: Props = $props();

  let deleting = $state(false);
  let deleteError = $state<string | null>(null);

  $effect(() => {
    if (thread) deleteError = null;
  });

  /** The thread on screen: the one in the address, or on Ask the one being written. */
  const openThread = $derived.by(() => {
    if (page.route.id === '/(app)/chat/[id]') return Number(page.params['id']);
    return page.route.id === '/(app)' ? chat.threadId : null;
  });

  function close(): void {
    if (!deleting) onclose();
  }

  async function confirmDelete(): Promise<void> {
    if (!thread) return;
    const { id } = thread;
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
    onclose();
    if (wasOpen) await goto(resolve('/(app)'));
    composerFocus.request();
  }
</script>

{#snippet footer()}
  <button type="button" class="btn btn-primary" disabled={deleting} onclick={confirmDelete}>
    <Icon name="trash" />{deleting ? 'Deleting…' : 'Delete'}
  </button>
  <button type="button" class="btn" onclick={close}>Cancel</button>
{/snippet}

<Dialog open={thread !== null} title="Delete this chat?" onclose={close} {footer}>
  <div class="space-y-2">
    {#if thread}
      <p>
        <strong class="font-semibold wrap-anywhere">{titleOf(thread)}</strong>
        and all its messages are deleted from JKU Hub. This cannot be undone.
      </p>
    {/if}
    {#if deleteError}
      <ErrorNotice title="Not deleted." message={deleteError} />
    {/if}
  </div>
</Dialog>
