<script lang="ts">
  import Icon from './Icon.svelte';

  interface Props {
    text: string;
    /** Read after "Copy" by screen readers, e.g. "the answer". */
    what: string;
  }
  let { text, what }: Props = $props();

  let note = $state<{ ok: boolean; text: string } | null>(null);
  let timer: ReturnType<typeof setTimeout> | undefined;

  async function copy(): Promise<void> {
    clearTimeout(timer);
    try {
      // Not there without a secure context (plain HTTP from another device).
      await navigator.clipboard.writeText(text);
      note = { ok: true, text: 'Copied' };
    } catch {
      note = { ok: false, text: 'Could not copy here' };
    }
    timer = setTimeout(() => (note = null), 2000);
  }

  $effect(() => () => clearTimeout(timer));
</script>

<span class="inline-flex items-center gap-1.5">
  <button
    type="button"
    class="btn btn-quiet min-h-8 gap-1.5 pointer-coarse:min-h-11 rounded-full px-2.5 py-0 text-[0.8125rem] hover:text-ink"
    onclick={copy}
  >
    <Icon name={note?.ok ? 'check' : 'copy'} />{note?.ok ? 'Copied' : 'Copy'}<span class="sr-only">
      {what}
    </span>
  </button>
  <span role="status" class="text-[0.8125rem] text-warn">{note && !note.ok ? note.text : ''}</span>
</span>
