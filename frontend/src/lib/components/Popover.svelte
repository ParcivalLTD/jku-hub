<script lang="ts">
  import { tick, type Snippet } from 'svelte';
  import type { ClassValue } from 'svelte/elements';

  interface Props {
    open: boolean;
    /** Referred to by the trigger's aria-controls. */
    id: string;
    label: string;
    /** The button that opens it: gets the focus back on Escape, and its clicks are not outside. */
    trigger: HTMLElement | undefined;
    onclose: () => void;
    class?: ClassValue;
    children: Snippet;
  }
  let { open, id, label, trigger, onclose, class: className, children }: Props = $props();

  let panel = $state<HTMLDivElement>();

  // Opened: the focus moves in, to the first control.
  $effect(() => {
    if (!open || !panel) return;
    const element = panel;
    void tick().then(() => {
      if (element.contains(document.activeElement)) return;
      element.querySelector<HTMLElement>('a[href], button:not(:disabled), input')?.focus();
    });
  });

  // A modal dialog opened from here (a confirmation, say) is not outside.
  const inside = (target: EventTarget | null): boolean =>
    target instanceof Node &&
    (panel?.contains(target) === true ||
      trigger?.contains(target) === true ||
      (target instanceof Element && target.closest('dialog[open]') !== null));

  function onpointerdown(event: PointerEvent): void {
    if (open && !inside(event.target)) onclose();
  }

  function onkeydown(event: KeyboardEvent): void {
    // A control inside that handles Escape itself (the search field) prevents the default.
    if (event.key !== 'Escape' || event.defaultPrevented) return;
    event.preventDefault();
    onclose();
    trigger?.focus();
  }

  // Tabbing away closes it. Without a new target the focus went nowhere (a click on text inside).
  function onfocusout(event: FocusEvent): void {
    if (event.relatedTarget instanceof Node && !inside(event.relatedTarget)) onclose();
  }
</script>

<svelte:document {onpointerdown} />

<div
  bind:this={panel}
  {id}
  role="dialog"
  tabindex="-1"
  aria-label={label}
  hidden={!open}
  class={['glass popover', className]}
  {onkeydown}
  {onfocusout}
>
  {@render children()}
</div>

<style>
  /* Glass, a little denser than the bars: text behind it must not compete with the text on it. */
  .popover {
    background-color: color-mix(in srgb, var(--c-glass) 45%, var(--c-page));
    border-radius: 20px;
  }

  .popover:not([hidden]) {
    animation: pop-in 220ms cubic-bezier(0.34, 1.36, 0.64, 1);
  }

  @keyframes pop-in {
    from {
      opacity: 0;
      transform: scale(0.96);
    }
  }

  @media (prefers-reduced-motion: reduce) {
    .popover:not([hidden]) {
      animation: none;
    }
  }
</style>
