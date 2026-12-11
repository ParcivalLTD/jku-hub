<script lang="ts">
  import type { Snippet } from 'svelte';
  import Icon from './Icon.svelte';

  interface Props {
    open: boolean;
    title: string;
    /** Shown instead of the plain title, e.g. with a link in it. */
    heading?: Snippet | undefined;
    /** "side" drops down under the header, "center" is a normal dialog. */
    placement?: 'center' | 'side';
    onclose: () => void;
    children: Snippet;
    footer?: Snippet | undefined;
  }
  let { open, title, heading, placement = 'center', onclose, children, footer }: Props = $props();

  const titleId = $props.id();
  let element: HTMLDialogElement;

  $effect(() => {
    if (open && !element.open) element.showModal();
    else if (!open && element.open) element.close();
  });

  // Escape and a click outside first send "cancel": the owner decides at once, and `open` then
  // closes the dialog. Left to the browser, the close event would come only a moment later, and a
  // dialog opened again meanwhile (Escape, then Enter at once) would be closed by that late event.
  function oncancel(event: Event): void {
    event.preventDefault();
    onclose();
  }

  // Should the browser close it anyway, the owner hears of it, unless it is open again by then.
  function onDialogClose(): void {
    if (!element.open) onclose();
  }
</script>

<!-- The native dialog traps focus, closes on Escape and gives the focus back afterwards. -->
<dialog
  bind:this={element}
  aria-labelledby={titleId}
  closedby="any"
  {oncancel}
  onclose={onDialogClose}
  class={[
    'card sheet max-h-[85dvh] w-[min(34rem,calc(100vw-1.5rem))] overflow-y-auto p-0 text-ink shadow-xl',
    placement === 'center' ? 'm-auto' : 'mt-14 mr-3 mb-auto ml-auto',
  ]}
>
  {#if open}
    <header
      class="sheet sticky top-0 z-[1] flex items-center gap-3 border-b border-line py-2 pr-2 pl-4"
    >
      <h2 id={titleId} class="min-w-0 flex-1 font-semibold wrap-anywhere">
        {#if heading}{@render heading()}{:else}{title}{/if}
      </h2>
      <button type="button" class="btn btn-quiet px-2" onclick={onclose} aria-label="Close">
        <Icon name="cross" size="1.1rem" />
      </button>
    </header>
    <div class="px-4 py-3">{@render children()}</div>
    {#if footer}
      <footer class="flex flex-wrap gap-2 border-t border-line px-4 py-3">
        {@render footer()}
      </footer>
    {/if}
  {/if}
</dialog>

<style>
  /* Near-opaque, so that text scrolled under the sticky header does not show through it. */
  .sheet {
    background-color: color-mix(in srgb, var(--c-card) 12%, var(--c-page));
  }

  dialog.sheet {
    border-radius: 22px;
  }
</style>
