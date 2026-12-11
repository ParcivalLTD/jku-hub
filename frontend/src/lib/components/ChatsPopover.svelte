<script lang="ts">
  import { afterNavigate } from '$app/navigation';
  import type { ChatThreadInfo } from '#lib/api/types.ts';
  import ChatList from './ChatList.svelte';
  import Icon from './Icon.svelte';
  import Popover from './Popover.svelte';

  interface Props {
    ondelete: (thread: ChatThreadInfo) => void;
  }
  let { ondelete }: Props = $props();

  let open = $state(false);
  let trigger = $state<HTMLButtonElement>();

  afterNavigate(() => {
    open = false;
  });
</script>

<div class="relative">
  <button
    bind:this={trigger}
    type="button"
    class="glass shell-tip-anchor inline-flex size-11 items-center justify-center rounded-full text-soft hover:text-ink focus-visible:rounded-full"
    aria-label="Recent chats"
    aria-expanded={open}
    aria-controls="chats-popover"
    onclick={() => (open = !open)}
  >
    <Icon name="clock" size="22px" />
    <span class="shell-tip shell-tip-below" aria-hidden="true">Recent chats</span>
  </button>
  <Popover
    {open}
    id="chats-popover"
    label="Recent chats"
    {trigger}
    onclose={() => (open = false)}
    class="absolute top-full right-0 z-40 mt-2 max-h-[min(32rem,calc(100dvh-6rem))] w-80 origin-top-right overflow-y-auto py-2"
  >
    <h2 class="section-label pt-1 pb-1.5">Recent chats</h2>
    <ChatList {ondelete} />
  </Popover>
</div>
