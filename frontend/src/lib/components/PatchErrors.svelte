<script lang="ts">
  import type { Deadline } from '#lib/api/types.ts';
  import type { DeadlineActions, PatchFailure } from '#lib/state/deadline-actions.svelte.ts';
  import { sentence } from '#lib/time.ts';
  import Icon from './Icon.svelte';

  interface Props {
    actions: DeadlineActions;
    deadlines: readonly Deadline[];
  }
  let { actions, deadlines }: Props = $props();

  function whatFailed({ patch }: PatchFailure): string {
    if (patch.done !== undefined) return patch.done ? 'not marked as done' : 'not reopened';
    return patch.hidden ? 'not hidden' : 'not shown again';
  }
</script>

<!-- Fixed, so a failed change is seen wherever the page is scrolled to. -->
<div role="alert" class="fixed right-3 bottom-3 left-3 z-20 space-y-2 sm:left-auto sm:w-96">
  {#each actions.failures as [id, failure] (id)}
    {@const deadline = deadlines.find((d) => d.id === id)}
    <!-- Glass under the wash, so that the page scrolling below does not show through. -->
    <div class="glass rounded-[14px] shadow-lg">
      <div class="notice notice-bad block">
        <p class="flex gap-2">
          <span class="notice-icon pt-px"><Icon name="alert" size="1.15rem" /></span>
          <span class="min-w-0 wrap-anywhere">
            <strong class="font-semibold">“{failure.title}” was {whatFailed(failure)}.</strong>
            {sentence(failure.message)} It is back to how it was.
          </span>
        </p>
        <div class="mt-2 flex justify-end gap-2">
          <button type="button" class="btn" onclick={() => actions.dismiss(id)}>Dismiss</button>
          {#if deadline}
            <button
              type="button"
              class="btn"
              onclick={() => actions.patch(deadline, failure.patch)}
            >
              Try again
            </button>
          {/if}
        </div>
      </div>
    </div>
  {/each}
</div>
