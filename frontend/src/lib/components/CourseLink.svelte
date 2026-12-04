<script lang="ts">
  import { resolve } from '$app/paths';
  import type { Snippet } from 'svelte';
  import type { ClassValue } from 'svelte/elements';
  import { courseParam } from '#lib/links.ts';

  interface Props {
    /** null: no known course, so the text is not a link. */
    courseKey: string | null | undefined;
    class?: ClassValue;
    children: Snippet;
  }
  let { courseKey, class: className, children }: Props = $props();
  const key = $derived(courseParam(courseKey));
</script>

{#if key}
  <a href={resolve('/(app)/courses/[key]', { key })} class={['title-link', className]}>
    {@render children()}
  </a>
{:else}
  <span class={className}>{@render children()}</span>
{/if}
