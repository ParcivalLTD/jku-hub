<script lang="ts">
  import type { PlanModule } from '#lib/api/types.ts';
  import { moduleEcts, planShares } from '#lib/planner.ts';

  interface Props {
    module: Pick<PlanModule, 'name' | 'ects_done' | 'ects_planned' | 'ects_required'>;
  }
  let { module }: Props = $props();
  const shares = $derived(planShares(module));
</script>

{#if shares}
  <div
    role="meter"
    aria-label="ECTS in {module.name}"
    aria-valuemin={0}
    aria-valuemax={module.ects_required}
    aria-valuenow={Math.min(Math.max(module.ects_done, 0), module.ects_required)}
    aria-valuetext={moduleEcts(module)}
    class="flex h-2.5 overflow-hidden rounded-full border border-line-strong bg-sunken"
  >
    <div class="h-full bg-accent" style:width="{shares.done}%"></div>
    <div class="planned-fill h-full" style:width="{shares.planned}%"></div>
  </div>
{/if}
