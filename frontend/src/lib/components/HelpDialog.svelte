<script lang="ts">
  import { SHORTCUTS } from '#lib/shortcuts.ts';
  import Dialog from './Dialog.svelte';

  interface Props {
    open: boolean;
    onclose: () => void;
  }
  let { open, onclose }: Props = $props();
</script>

<Dialog {open} title="Keyboard shortcuts" {onclose}>
  <dl class="grid grid-cols-[auto_1fr] items-center gap-x-5 gap-y-2">
    {#each SHORTCUTS as shortcut (shortcut.label)}
      <dt class="flex gap-1">
        {#each shortcut.keys as key, i (i)}
          <kbd
            class="min-w-6 rounded border border-line-strong bg-sunken px-1.5 text-center font-mono text-sm"
          >
            {key}
          </kbd>
        {/each}
      </dt>
      <dd>{shortcut.label}</dd>
    {/each}
  </dl>
  <p class="mt-3 text-sm text-faint">Shortcuts are off while you type in a field.</p>
  <p class="mt-1 text-sm text-faint">All times are Europe/Vienna.</p>
</Dialog>
