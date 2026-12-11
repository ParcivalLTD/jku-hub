<script lang="ts">
  interface Props {
    lines?: number;
    label?: string;
  }
  let { lines = 3, label = 'Loading…' }: Props = $props();
</script>

<div role="status" class="animate-pulse space-y-3 p-4">
  <span class="sr-only">{label}</span>
  {#each { length: lines }, i (i)}
    <div class="h-4 rounded-full bg-sunken" style:width="{92 - ((i * 23) % 50)}%"></div>
  {/each}
</div>
