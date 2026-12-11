<script lang="ts">
  import ExternalLink from './ExternalLink.svelte';
  import { parseMarkdown, type Inline } from '#lib/markdown.ts';

  interface Props {
    /** Untrusted Markdown, e.g. Claude's answer: rendered as Svelte elements, never as HTML. */
    text: string;
  }
  let { text }: Props = $props();
  const blocks = $derived(parseMarkdown(text));
</script>

{#snippet inlines(nodes: Inline[])}
  {#each nodes as node, i (i)}
    {#if node.type === 'text'}{node.text}{:else if node.type === 'break'}<br
      />{:else if node.type === 'strong'}<strong>
        {@render inlines(node.children)}
      </strong>{:else if node.type === 'em'}<em>
        {@render inlines(node.children)}
      </em>{:else if node.type === 'code'}<code class="md-code">
        {node.text}
      </code>{:else}<ExternalLink url={node.href} hint="opens JKU in a new tab">
        {@render inlines(node.children)}
      </ExternalLink>{/if}
  {/each}
{/snippet}

<div class="markdown">
  {#each blocks as block (block.key)}
    {#if block.type === 'paragraph'}
      <p>{@render inlines(block.children)}</p>
    {:else if block.type === 'heading'}
      <svelte:element this={`h${block.level + 2}`} class="md-heading">
        {@render inlines(block.children)}
      </svelte:element>
    {:else if block.type === 'list'}
      <svelte:element
        this={block.ordered ? 'ol' : 'ul'}
        start={block.ordered ? block.start : undefined}
      >
        {#each block.items as item, i (i)}
          <li>
            {@render inlines(item.children)}
            {#if item.sublist}
              <svelte:element
                this={item.sublist.ordered ? 'ol' : 'ul'}
                start={item.sublist.ordered ? item.sublist.start : undefined}
              >
                {#each item.sublist.items as sub, j (j)}
                  <li>{@render inlines(sub.children)}</li>
                {/each}
              </svelte:element>
            {/if}
          </li>
        {/each}
      </svelte:element>
    {:else if block.type === 'code'}
      <pre class="md-pre">{block.text}</pre>
    {:else}
      <div class="md-table">
        <table>
          <thead>
            <tr>
              {#each block.header as cell, c (c)}
                <th>{@render inlines(cell)}</th>
              {/each}
            </tr>
          </thead>
          <tbody>
            {#each block.rows as row, r (r)}
              <tr>
                {#each row as cell, c (c)}
                  <td>{@render inlines(cell)}</td>
                {/each}
              </tr>
            {/each}
          </tbody>
        </table>
      </div>
    {/if}
  {/each}
</div>

<style>
  /* Modest spacing with the app's tokens; a later pass retunes the look. */
  .markdown {
    overflow-wrap: anywhere;
  }
  .markdown > :global(* + *) {
    margin-top: 0.6em;
  }
  .md-heading {
    font-weight: 600;
    line-height: 1.3;
  }
  .markdown > :global(* + .md-heading) {
    margin-top: 1em;
  }
  ul,
  ol {
    padding-left: 1.4em;
  }
  ul {
    list-style: disc;
  }
  ol {
    list-style: decimal;
  }
  li > ul,
  li > ol {
    margin-top: 0.15em;
  }
  li + li {
    margin-top: 0.15em;
  }
  ul ul {
    list-style: circle;
  }
  .md-code,
  .md-pre {
    font-family: var(--font-mono);
    font-size: 0.9em;
    background: var(--c-sunken);
    border-radius: 4px;
  }
  .md-code {
    padding: 0.05em 0.3em;
  }
  .md-pre {
    padding: 0.6em 0.8em;
    overflow-x: auto;
    white-space: pre;
  }
  .md-table {
    overflow-x: auto;
  }
  table {
    border-collapse: collapse;
  }
  th,
  td {
    /* Words stay whole; a wide table scrolls sideways in .md-table instead. */
    overflow-wrap: normal;
    word-break: normal;
    min-width: 6ch;
    padding: 0.25em 0.6em;
    border: 1px solid var(--c-line);
    text-align: left;
    vertical-align: top;
  }
  th {
    font-weight: 600;
    background: var(--c-sunken);
  }
</style>
