<script lang="ts">
  import { onMount } from 'svelte';
  import { composerAction, MAX_QUESTION, questionCounter } from '#lib/ask.ts';
  import { composerFocus } from '#lib/state/composer-focus.svelte.ts';
  import Icon from './Icon.svelte';

  interface Props {
    /** Asks; false when the question was not taken, e.g. while an answer is being written. */
    onsend: (question: string) => boolean;
    onstop: () => void;
    streaming: boolean;
    /** Why asking is not possible now; the composer is off while it is set. */
    disabledReason?: string | null;
    /** Takes the focus when it appears, e.g. on the thread page after asking on the home page. */
    autofocus?: boolean;
  }
  let { onsend, onstop, streaming, disabledReason = null, autofocus = false }: Props = $props();

  const id = $props.id();
  let value = $state('');
  let field = $state<HTMLTextAreaElement>();

  const disabled = $derived(disabledReason !== null);
  const counter = $derived(questionCounter(value.length));
  const canSend = $derived(!disabled && !streaming && value.trim() !== '');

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
    if (!field) return;
    field.style.height = 'auto';
    field.style.height = `${Math.min(field.scrollHeight, 240)}px`;
  });
</script>

<form
  class="mx-auto w-full max-w-3xl"
  onsubmit={(event) => {
    event.preventDefault();
    send();
  }}
>
  <label for="{id}-q" class="sr-only">Ask Claude</label>
  <div
    class={[
      'flex items-end gap-2 rounded-xl border border-line-strong bg-card p-2 shadow-sm',
      'focus-within:border-accent',
      disabled && 'opacity-70',
    ]}
  >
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
      placeholder="Ask about your classes, deadlines, grades…"
      class="max-h-60 min-h-10 flex-1 resize-none bg-transparent px-2 py-2 outline-none"></textarea>
    {#if streaming}
      <button type="button" class="btn" onclick={stop}><Icon name="stop" />Stop</button>
    {:else}
      <button type="submit" class="btn btn-primary" disabled={!canSend}>
        <Icon name="arrow" />Send
      </button>
    {/if}
  </div>
  <div class="mt-1.5 flex flex-wrap items-start justify-between gap-x-3 gap-y-1 text-xs text-faint">
    <p id="{id}-privacy" class="min-w-0 flex-1 basis-64">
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
  </div>
  {#if disabledReason}
    <p id="{id}-why" class="mt-1 text-sm text-soft">{disabledReason}</p>
  {/if}
</form>
