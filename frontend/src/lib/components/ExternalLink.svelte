<script lang="ts">
  import type { Snippet } from 'svelte';
  import type { ClassValue } from 'svelte/elements';
  import { externalUrl } from '#lib/links.ts';

  interface Props {
    /** From the API. Anything that is not http(s) is shown as plain text instead. */
    url: string | null | undefined;
    /** Read out after the text, e.g. "opens Moodle in a new tab". */
    hint: string;
    class?: ClassValue;
    children: Snippet;
  }
  let { url, hint, class: className, children }: Props = $props();
  const href = $derived(externalUrl(url));
</script>

{#if href}
  <!-- eslint-disable-next-line svelte/no-navigation-without-resolve -- leaves the app -->
  <a {href} class={['link', className]} target="_blank" rel="noopener noreferrer">
    {@render children()}<span class="sr-only"> ({hint})</span>
  </a>
{:else}
  <span class={className}>{@render children()}</span>
{/if}
