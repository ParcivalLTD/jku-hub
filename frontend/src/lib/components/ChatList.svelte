<script lang="ts">
  import { resolve } from '$app/paths';
  import { page } from '$app/state';
  import type { ChatThreadInfo } from '#lib/api/types.ts';
  import { chat, chatThreads } from '#lib/state/chat.svelte.ts';
  import Icon from './Icon.svelte';
  import { RECENT, titleOf } from './shell.ts';

  interface Props {
    /** Asks to delete a chat; the shell confirms first. */
    ondelete: (thread: ChatThreadInfo) => void;
  }
  let { ondelete }: Props = $props();

  /** The thread on screen: the one in the address, or on Ask the one being written. */
  const openThread = $derived.by(() => {
    if (page.route.id === '/(app)/chat/[id]') return Number(page.params['id']);
    return page.route.id === '/(app)' ? chat.threadId : null;
  });
  const recent = $derived(chatThreads.list.slice(0, RECENT));
</script>

{#if chatThreads.error && recent.length === 0}
  <p class="px-4 py-3 text-sm text-soft">Could not load the chats.</p>
{:else}
  <ul class="grouped">
    {#each recent as thread (thread.id)}
      {@const current = thread.id === openThread}
      <li class={['group grouped-row gap-1 py-0 pr-1', current && 'bg-accent-wash']}>
        <a
          href={resolve('/(app)/chat/[id]', { id: String(thread.id) })}
          aria-current={current ? 'page' : undefined}
          class={[
            'min-w-0 flex-1 truncate py-3 text-[0.9375rem]',
            current ? 'font-semibold text-ink' : 'text-ink hover:text-accent',
          ]}
          title={titleOf(thread)}
        >
          {titleOf(thread)}
        </a>
        <button
          type="button"
          class={[
            'btn btn-quiet size-10 shrink-0 rounded-full p-0 hover:text-bad pointer-coarse:size-11',
            !current &&
              'pointer-fine:opacity-0 pointer-fine:group-focus-within:opacity-100 pointer-fine:group-hover:opacity-100',
          ]}
          aria-haspopup="dialog"
          onclick={() => ondelete(thread)}
        >
          <Icon name="trash" /><span class="sr-only">Delete chat: {titleOf(thread)}</span>
        </button>
      </li>
    {:else}
      <li class="grouped-row text-sm text-soft">No chats yet.</li>
    {/each}
  </ul>
{/if}
