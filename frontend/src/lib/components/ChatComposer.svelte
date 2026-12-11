<script lang="ts">
  import { onMount } from 'svelte';
  import { composerAction, MAX_QUESTION, questionCounter } from '#lib/ask.ts';
  import { composerFocus } from '#lib/state/composer-focus.svelte.ts';

  interface Props {
    /** Asks; false when the question was not taken, e.g. while an answer is being written. */
    onsend: (question: string) => boolean;
    onstop: () => void;
    streaming: boolean;
    /** Why asking is not possible now; the composer is off while it is set. */
    disabledReason?: string | null;
    /** Takes the focus when it appears, e.g. on the thread page after asking on the home page. */
    autofocus?: boolean;
    /**
     * `hero`: the large card on the home page, with the note on what Claude reads.
     * `pill`: pinned under a conversation, for follow-ups; the note is for screen readers only.
     */
    variant?: 'hero' | 'pill';
  }
  let {
    onsend,
    onstop,
    streaming,
    disabledReason = null,
    autofocus = false,
    variant = 'hero',
  }: Props = $props();

  const id = $props.id();
  let value = $state('');
  let field = $state<HTMLTextAreaElement>();

  const disabled = $derived(disabledReason !== null);
  const counter = $derived(questionCounter(value.length));
  const canSend = $derived(!disabled && !streaming && value.trim() !== '');
  const placeholder = $derived(
    streaming
      ? 'Answering…'
      : variant === 'pill'
        ? 'Ask a follow-up…'
        : 'Ask about your classes, deadlines, grades…',
  );

  onMount(() => {
    if (autofocus) field?.focus();
  });

  // Asked for by the page: after Try again, New chat or deleting a chat.
  $effect(() => {
    if (composerFocus.wanted && field) {
      if (!disabled) field.focus();
      composerFocus.done();
    }
  });

  function send(): void {
    if (!canSend) return;
    if (onsend(value.trim())) value = '';
    field?.focus();
  }

  function stop(): void {
    onstop();
    field?.focus();
  }

  function onkeydown(event: KeyboardEvent): void {
    if (composerAction(event) !== 'send') return;
    event.preventDefault();
    send();
  }

  // Grows with the text up to about ten lines, then scrolls.
  $effect(() => {
    void value;
    void variant;
    if (!field) return;
    field.style.height = 'auto';
    field.style.height = `${Math.min(field.scrollHeight, 240)}px`;
  });
</script>

<form
  class={['composer glass mx-auto w-full', variant, disabled && 'off']}
  onsubmit={(event) => {
    event.preventDefault();
    send();
  }}
>
  <label for="{id}-q" class="sr-only">Ask Claude</label>
  <div class="row">
    <textarea
      id="{id}-q"
      bind:this={field}
      bind:value
      {onkeydown}
      rows="1"
      maxlength={MAX_QUESTION}
      {disabled}
      readonly={streaming}
      aria-disabled={streaming || undefined}
      aria-describedby={[disabled && `${id}-why`, counter && `${id}-count`, `${id}-privacy`]
        .filter(Boolean)
        .join(' ')}
      {placeholder}
      class="min-w-0 flex-1 resize-none bg-transparent text-ink outline-none"></textarea>
    {#if variant === 'pill'}
      {@render action()}
    {/if}
  </div>
  <div class="meta">
    <p id="{id}-privacy" class={['min-w-0 flex-1', variant === 'pill' && 'sr-only']}>
      Questions and the JKU Hub data needed to answer them go to Anthropic (Claude). The assistant
      can only read; it changes nothing.
    </p>
    {#if counter}
      <p
        id="{id}-count"
        class={['tabular-nums', value.length >= MAX_QUESTION && 'font-semibold text-warn']}
      >
        {counter}
      </p>
    {/if}
    {#if variant === 'hero'}
      {@render action()}
    {/if}
  </div>
  {#if disabledReason}
    <p id="{id}-why" class="why">{disabledReason}</p>
  {/if}
</form>

{#snippet action()}
  {#if streaming}
    <button type="button" class="round stop" onclick={stop}>
      <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true">
        <rect x="1" y="1" width="12" height="12" rx="2.5" fill="currentColor" />
      </svg>
      <span class="sr-only">Stop answering</span>
    </button>
  {:else}
    <button type="submit" class="round send" disabled={!canSend}>
      <svg
        width="20"
        height="20"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        stroke-width="2.4"
        stroke-linecap="round"
        stroke-linejoin="round"
        aria-hidden="true"
      >
        <path d="M12 19.5V5M5.5 11.5L12 5l6.5 6.5" />
      </svg>
      <span class="sr-only">Send</span>
    </button>
  {/if}
{/snippet}

<style>
  .composer {
    border-radius: 28px;
  }

  .composer:focus-within {
    border-color: var(--c-accent);
  }

  .hero {
    padding: 1.125rem 1rem 0.75rem 1.25rem;
  }

  .pill {
    max-width: 760px;
    padding: 0.375rem 0.375rem 0.375rem 1.25rem;
  }

  .off {
    opacity: 0.8;
  }

  textarea {
    font-size: 1.0625rem;
    line-height: 1.45;
    max-height: 15rem;
  }

  .hero textarea {
    min-height: 3.25rem;
    padding: 0.125rem 0.25rem 0.5rem 0;
  }

  .pill textarea {
    min-height: 2.5rem;
    padding: 0.5rem 0;
  }

  .row {
    display: flex;
    align-items: flex-end;
    gap: 0.5rem;
  }

  .meta {
    display: flex;
    flex-wrap: wrap;
    align-items: flex-end;
    justify-content: space-between;
    gap: 0.25rem 0.75rem;
    font-size: 0.8125rem;
    line-height: 1.4;
    color: var(--c-soft);
  }

  .pill .meta p:not(.sr-only) {
    padding: 0 0.75rem 0.375rem 0;
  }

  .why {
    margin-top: 0.375rem;
    font-size: 0.8125rem;
    color: var(--c-soft);
  }

  .pill .why {
    padding: 0 0.75rem 0.375rem 0;
  }

  .round {
    display: inline-flex;
    flex-shrink: 0;
    align-items: center;
    justify-content: center;
    width: 2.5rem;
    height: 2.5rem;
    border-radius: 9999px;
    transition:
      background-color 160ms ease,
      transform 160ms ease;
  }

  @media (pointer: coarse) {
    .round {
      width: 2.75rem;
      height: 2.75rem;
    }
  }

  .send {
    background: var(--c-accent-fill);
    color: var(--c-on-accent);
  }

  .send:hover:not(:disabled) {
    background: var(--c-accent-hover);
  }

  .send:disabled {
    background: var(--c-sunken);
    color: var(--c-soft);
    cursor: not-allowed;
  }

  .stop {
    background: var(--c-ink);
    color: var(--c-page);
  }

  .round:active:not(:disabled) {
    transform: scale(0.94);
  }

  .hero .round {
    margin-left: auto;
  }
</style>
