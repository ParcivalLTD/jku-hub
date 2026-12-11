<script lang="ts">
  import { theme } from '#lib/state/theme.svelte.ts';
  import type { ThemeChoice } from '#lib/theme.ts';

  const CHOICES: readonly { value: ThemeChoice; label: string }[] = [
    { value: 'system', label: 'System' },
    { value: 'light', label: 'Light' },
    { value: 'dark', label: 'Dark' },
  ];
</script>

<div role="group" aria-label="Theme" class="segmented glass flex w-full">
  {#each CHOICES as choice (choice.value)}
    <button
      type="button"
      class="flex-1 px-2 pointer-coarse:min-h-11"
      aria-pressed={theme.choice === choice.value}
      onclick={() => theme.setChoice(choice.value)}
    >
      {choice.label}
    </button>
  {/each}
</div>
