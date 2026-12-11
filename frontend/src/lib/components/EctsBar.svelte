<script lang="ts">
  import { ectsOf, percent } from '#lib/grades.ts';

  interface Props {
    label: string;
    done: number;
    /** Without a total there is no bar; the number next to it says it all. */
    total: number | null;
    thick?: boolean;
  }
  let { label, done, total, thick = false }: Props = $props();
  const share = $derived(percent(done, total));
</script>

{#if share !== null && total !== null}
  <div
    role="meter"
    aria-label={label}
    aria-valuemin={0}
    aria-valuemax={total}
    aria-valuenow={Math.min(Math.max(done, 0), total)}
    aria-valuetext={ectsOf(done, total)}
    class={[
      'overflow-hidden rounded-full border border-line-strong bg-sunken',
      thick ? 'h-2.5' : 'h-2',
    ]}
  >
    <div class="h-full rounded-full bg-accent" style:width="{share}%"></div>
  </div>
{/if}
