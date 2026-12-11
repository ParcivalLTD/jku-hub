<script lang="ts">
  import { sentence } from '#lib/time.ts';
  import Icon from './Icon.svelte';

  interface Props {
    title: string;
    message: string;
    /** For a failed refresh while older data is still on screen. */
    note?: string | undefined;
    onretry?: (() => void) | undefined;
    busy?: boolean;
  }
  let { title, message, note, onretry, busy = false }: Props = $props();
</script>

<div
  role="alert"
  class="flex flex-wrap items-center gap-x-3 gap-y-2 rounded-[14px] border border-bad bg-bad-wash px-3.5 py-2.5 text-sm"
>
  <span class="text-bad"><Icon name="alert" size="1.15rem" /></span>
  <p class="min-w-0 flex-1 basis-52">
    <strong class="font-semibold">{title}</strong>
    {sentence(message)}
    {note ?? ''}
  </p>
  {#if onretry}
    <button type="button" class="btn" onclick={onretry} disabled={busy}>
      {busy ? 'Trying…' : 'Try again'}
    </button>
  {/if}
</div>
