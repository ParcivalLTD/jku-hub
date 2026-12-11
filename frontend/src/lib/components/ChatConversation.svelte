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
  <p class="mb-2 flex items-center gap-1.5 text-[0.8125rem] font-semibold text-accent">
    <Icon name="spark" />Claude
  </p>
{/snippet}

{#snippet question(text: string, rise: boolean)}
  <div class="flex justify-end">
    <p class={['bubble whitespace-pre-wrap wrap-anywhere', rise && 'bubble-rise']}>{text}</p>
  </div>
{/snippet}

{#snippet notice(text: string)}
  <p class="card mt-4 flex gap-2.5 px-4 py-3 text-[0.9375rem]">
    <span class="pt-0.5 text-warn"><Icon name="info" /></span>{text}
  </p>
{/snippet}

<div class="relative flex min-h-0 flex-1 flex-col">
  <div bind:this={list} {onscroll} class="relative min-h-0 flex-1 overflow-y-auto">
    <ol class="conversation mx-auto w-full max-w-[760px] space-y-7 pt-4" aria-label="Conversation">
      {#each turns as turn, i (i)}
        <li>
          {#if turn.role === 'user'}
            {@render question(turn.text, false)}
            {#if unanswered(turn, i)}
              <p class="mt-1.5 text-right text-[0.8125rem] text-soft">
                {isStopped(chat.threadId, questionIndex(i)) ? 'Stopped' : 'No answer'}
              </p>
            {/if}
          {:else}
            <div>
              {@render claudeLabel()}
              {#if toolSummary(turn.tools)}
                <p class="tool-pill mb-3"><Icon name="check" />{toolSummary(turn.tools)}</p>
              {/if}
              <Markdown text={turn.text} />
              {#if turn.notice}{@render notice(turn.notice)}{/if}
              {#if turn.text}
                <div class="mt-2 -ml-2.5 flex flex-wrap items-center gap-1">
                  <CopyButton text={turn.text} what="the answer" />
                </div>
              {/if}
            </div>
          {/if}
        </li>
      {/each}

      {#if pending}
        <li>
          {@render question(pending.question, true)}
        </li>
        <li>
          {#if pending.streaming || pending.text || pending.tools.length > 0}
            <div aria-busy={pending.streaming}>
              {@render claudeLabel()}
              {#if pending.tools.length > 0}
                <ul class="mb-3 flex flex-wrap gap-1.5">
                  {#each liveToolChips(pending.tools, pending.streaming && pending.text === '') as chip, i (i)}
                    <li class="tool-pill">
                      {#if chip.active}
                        <span class="spinner" aria-hidden="true"></span>
                      {:else}
                        <Icon name="check" />
                      {/if}
                      {chip.label}
                    </li>
                  {/each}
                </ul>
              {/if}
              {#if pending.text}
                <Markdown text={pending.text} caret={pending.streaming} />
              {:else if pending.streaming}
                <span class="caret" aria-hidden="true"></span>
              {/if}
              {#if pending.streaming}
                <span class="sr-only">Claude is writing…</span>
              {/if}
              {#if pending.notice}{@render notice(pending.notice)}{/if}
            </div>
          {/if}
          {#if pending.error}
            <div class="mt-3">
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
    <button type="button" class="jump glass" onclick={jump}>
      <Icon name="down" />Jump to latest
    </button>
  {/if}
</div>

<p aria-live="polite" class="sr-only">{announcement}</p>

<style>
  /* The last line stays clear of the composer pinned over the bottom of the conversation. */
  .conversation {
    padding-bottom: calc(var(--composer-space, 0px) + var(--tabbar-space) + 2.5rem);
  }

  .bubble {
    transform-origin: bottom right;
    max-width: 72%;
    padding: 11px 16px;
    border-radius: 20px 20px 6px 20px;
    background: var(--c-accent-fill);
    color: var(--c-on-accent);
    font-size: 1rem;
    line-height: 1.45;
  }

  .tool-pill {
    display: inline-flex;
    align-items: center;
    gap: 0.375rem;
    height: 28px;
    padding: 0 0.75rem 0 0.625rem;
    border: 1px solid var(--c-glass-border);
    border-radius: 14px;
    background: var(--c-card);
    box-shadow: 0 1px 4px rgb(0 0 0 / 6%);
    -webkit-backdrop-filter: var(--c-glass-blur);
    backdrop-filter: var(--c-glass-blur);
    font-size: 0.8125rem;
    font-weight: 500;
    color: var(--c-soft);
    white-space: nowrap;
  }

  .spinner {
    width: 12px;
    height: 12px;
    border: 2px solid currentColor;
    border-top-color: transparent;
    border-radius: 9999px;
  }

  .caret {
    display: inline-block;
    width: 2px;
    height: 1.15em;
    vertical-align: text-bottom;
    background: var(--c-accent);
    border-radius: 1px;
  }

  .jump {
    position: absolute;
    left: 50%;
    bottom: calc(var(--composer-space, 0px) + var(--tabbar-space) + 1.75rem);
    display: inline-flex;
    align-items: center;
    gap: 0.375rem;
    min-height: 2.25rem;
    padding: 0 1rem;
    border-radius: 9999px;
    font-size: 0.875rem;
    font-weight: 500;
    color: var(--c-ink);
    transform: translateX(-50%);
  }

  @media (pointer: coarse) {
    .jump {
      min-height: 2.75rem;
    }
  }

  @media (prefers-reduced-motion: no-preference) {
    .bubble-rise {
      animation: bubble-rise 250ms cubic-bezier(0.2, 0.8, 0.2, 1) both;
    }

    .spinner {
      animation: spin 0.8s linear infinite;
    }

    .caret {
      animation: blink 1s steps(1) infinite;
    }
  }

  @keyframes bubble-rise {
    from {
      opacity: 0;
      transform: translateY(10px) scale(0.98);
    }
  }

  @keyframes spin {
    to {
      transform: rotate(360deg);
    }
  }

  @keyframes blink {
    50% {
      opacity: 0;
    }
  }
</style>
