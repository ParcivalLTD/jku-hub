<script lang="ts">
  import { tick } from 'svelte';
  import type { ChatTurn } from '#lib/api/types.ts';
  import { answerAnnouncement, isAtBottom, liveToolChips, toolSummary } from '#lib/ask.ts';
  import { chat } from '#lib/state/chat.svelte.ts';
  import { composerFocus } from '#lib/state/composer-focus.svelte.ts';
  import { isStopped } from '#lib/state/stopped.svelte.ts';
  import CopyButton from './CopyButton.svelte';
  import ErrorNotice from './ErrorNotice.svelte';
  import Icon from './Icon.svelte';
  import Markdown from './Markdown.svelte';

  const turns = $derived(chat.view.turns);
  const pending = $derived(chat.view.pending);

  let list = $state<HTMLElement>();
  let atBottom = $state(true);

  /** A question with no answer after it: stopped here, or failed earlier. */
  const unanswered = (turn: ChatTurn, i: number): boolean =>
    turn.role === 'user' && turns[i + 1]?.role !== 'assistant';

  /** Which of the thread's questions the turn is, from 0. */
  const questionIndex = (i: number): number =>
    turns.slice(0, i).filter((turn) => turn.role === 'user').length;

  function onscroll(): void {
    if (list) atBottom = isAtBottom(list);
  }

  function jump(): void {
    list?.scrollTo({ top: list.scrollHeight });
    atBottom = true;
  }

  // Follows new text only while the reader is at the bottom.
  $effect(() => {
    void turns.length;
    void pending?.text;
    void pending?.tools.length;
    void pending?.error;
    if (!atBottom) return;
    void tick().then(() => list?.scrollTo({ top: list.scrollHeight }));
  });

  // A new question always scrolls to it.
  $effect(() => {
    if (pending?.streaming && pending.text === '') {
      atBottom = true;
      void tick().then(() => list?.scrollTo({ top: list.scrollHeight }));
    }
  });

  // Announced once when the answer ends, not with every piece of text.
  let announcement = $state('');
  let wasStreaming = chat.streaming;
  $effect(() => {
    const streaming = chat.streaming;
    if (streaming === wasStreaming) return;
    wasStreaming = streaming;
    if (streaming) {
      announcement = '';
      return;
    }
    announcement = answerAnnouncement(chat.view);
  });

  function retry(): void {
    if (chat.retry()) composerFocus.request();
  }

  function errorTitle(status: number | null): string {
    if (status === 409) return 'Claude cannot answer now.';
    if (status === 0) return 'Not sent.';
    return 'The answer failed.';
  }
</script>

{#snippet claudeLabel()}
  <p class="mb-1 flex items-center gap-1 text-xs font-semibold text-accent">
    <Icon name="spark" />Claude
  </p>
{/snippet}

{#snippet question(text: string)}
  <div class="flex justify-end">
    <p
      class="max-w-[85%] rounded-2xl rounded-br-sm bg-accent-wash px-3.5 py-2 whitespace-pre-wrap wrap-anywhere"
    >
      {text}
    </p>
  </div>
{/snippet}

<div class="relative flex min-h-0 flex-1 flex-col">
  <div bind:this={list} {onscroll} class="relative min-h-0 flex-1 overflow-y-auto">
    <ol class="mx-auto w-full max-w-3xl space-y-5 py-4" aria-label="Conversation">
      {#each turns as turn, i (i)}
        <li>
          {#if turn.role === 'user'}
            {@render question(turn.text)}
            {#if unanswered(turn, i)}
              <p class="mt-1 text-right text-xs text-faint">
                {isStopped(chat.threadId, questionIndex(i)) ? 'Stopped' : 'No answer'}
              </p>
            {/if}
          {:else}
            <div>
              {@render claudeLabel()}
              <Markdown text={turn.text} />
              {#if turn.notice}
                <p class="mt-2 flex gap-2 rounded-lg bg-sunken px-3 py-2 text-sm">
                  <span class="pt-0.5 text-warn"><Icon name="info" /></span>{turn.notice}
                </p>
              {/if}
              <div class="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-faint">
                {#if toolSummary(turn.tools)}<span>{toolSummary(turn.tools)}</span>{/if}
                {#if turn.text}<CopyButton text={turn.text} what="the answer" />{/if}
              </div>
            </div>
          {/if}
        </li>
      {/each}

      {#if pending}
        <li>
          {@render question(pending.question)}
        </li>
        <li>
          {#if pending.streaming || pending.text || pending.tools.length > 0}
            <div aria-busy={pending.streaming}>
              {@render claudeLabel()}
              {#if pending.tools.length > 0}
                <ul class="mb-2 flex flex-wrap gap-1.5 text-xs">
                  {#each liveToolChips(pending.tools, pending.streaming && pending.text === '') as chip, i (i)}
                    <li
                      class={[
                        'rounded-full border border-line px-2 py-0.5',
                        chip.active ? 'text-accent' : 'text-faint',
                      ]}
                    >
                      {chip.label}
                    </li>
                  {/each}
                </ul>
              {/if}
              {#if pending.text}<Markdown text={pending.text} />{/if}
              {#if pending.streaming}
                <span class="caret" aria-hidden="true"></span>
                <span class="sr-only">Claude is writing…</span>
              {/if}
              {#if pending.notice}
                <p class="mt-2 flex gap-2 rounded-lg bg-sunken px-3 py-2 text-sm">
                  <span class="pt-0.5 text-warn"><Icon name="info" /></span>{pending.notice}
                </p>
              {/if}
            </div>
          {/if}
          {#if pending.error}
            <div class="mt-2">
              <ErrorNotice
                title={errorTitle(chat.errorStatus)}
                message={pending.error}
                onretry={retry}
              />
            </div>
          {/if}
        </li>
      {/if}
    </ol>
  </div>

  {#if !atBottom}
    <button
      type="button"
      class="btn absolute bottom-3 left-1/2 -translate-x-1/2 shadow-md"
      onclick={jump}
    >
      <Icon name="down" />Jump to latest
    </button>
  {/if}
</div>

<p aria-live="polite" class="sr-only">{announcement}</p>

<style>
  .caret {
    display: inline-block;
    width: 0.5rem;
    height: 1.1em;
    vertical-align: text-bottom;
    background: currentColor;
    animation: blink 1s steps(1) infinite;
  }
  @keyframes blink {
    50% {
      opacity: 0;
    }
  }
  @media (prefers-reduced-motion: reduce) {
    .caret {
      animation: none;
    }
  }
</style>
