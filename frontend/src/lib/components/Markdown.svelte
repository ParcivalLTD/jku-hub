<script lang="ts">
  import ExternalLink from './ExternalLink.svelte';
  import { parseMarkdown, type Inline } from '#lib/markdown.ts';

  interface Props {
    /** Untrusted Markdown, e.g. Claude's answer: rendered as Svelte elements, never as HTML. */
    text: string;
    /** The answer is still being written: a caret marks where the text goes on. */
    caret?: boolean;
  }
  let { text, caret = false }: Props = $props();
  const blocks = $derived(parseMarkdown(text));
  /** The caret sits at the end of the last line when that is a paragraph or a heading. */
  const inlineCaret = $derived(
    caret && (blocks.at(-1)?.type === 'paragraph' || blocks.at(-1)?.type === 'heading'),
  );
</script>

{#snippet caretMark()}<span class="caret" aria-hidden="true"></span>{/snippet}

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

<div class={['markdown', caret && 'writing']}>
  {#each blocks as block, b (block.key)}
    {@const last = inlineCaret && b === blocks.length - 1}
    {#if block.type === 'paragraph'}
      <p>
        {@render inlines(block.children)}{#if last}{@render caretMark()}{/if}
      </p>
    {:else if block.type === 'heading'}
      <svelte:element this={`h${block.level + 2}`} class="md-heading">
        {@render inlines(block.children)}{#if last}{@render caretMark()}{/if}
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
      <div class="md-table card">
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
  {#if caret && !inlineCaret}{@render caretMark()}{/if}
</div>

<style>
  .markdown {
    font-size: 1rem;
    line-height: 1.6;
    color: var(--c-ink);
    overflow-wrap: anywhere;
  }
  .markdown > :global(* + *) {
    margin-top: 0.75em;
  }
  .md-heading {
    font-weight: 600;
    line-height: 1.3;
  }
  .markdown > :global(* + .md-heading) {
    margin-top: 1.1em;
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
    margin-top: 0.2em;
  }
  ul ul {
    list-style: circle;
  }
  .markdown :global(a) {
    color: var(--c-accent);
  }
  .md-code,
  .md-pre {
    font-family: var(--font-mono);
    font-size: 0.875em;
    background: var(--c-sunken);
  }
  .md-code {
    padding: 0.1em 0.35em;
    border-radius: 6px;
  }
  .md-pre {
    padding: 0.75em 1em;
    border-radius: 12px;
    line-height: 1.5;
    overflow-x: auto;
    white-space: pre;
  }
  /* A wide table scrolls sideways inside its card. */
  .md-table {
    overflow-x: auto;
    border-radius: 18px;
  }
  table {
    min-width: 100%;
    border-collapse: collapse;
  }
  th,
  td {
    /* Words stay whole; a wide table scrolls sideways in .md-table instead. */
    overflow-wrap: normal;
    word-break: normal;
    min-width: 6ch;
    padding: 11px 16px;
    text-align: left;
    vertical-align: top;
  }
  th {
    font-size: 0.8125rem;
    font-weight: 600;
    color: var(--c-soft);
  }
  tr + tr,
  tbody tr {
    border-top: 1px solid var(--c-line);
  }
  /* While the answer is written, new text fades in block by block (a block's key stays while
     it grows). Not after: the finished answer replaces the written one without a flash. */
  @media (prefers-reduced-motion: no-preference) {
    .writing > :global(:not(.caret)) {
      animation: md-in 320ms ease-out both;
    }
  }
  @keyframes md-in {
    from {
      opacity: 0;
    }
  }
  .caret {
    display: inline-block;
    width: 2px;
    height: 1.15em;
    margin-left: 2px;
    vertical-align: text-bottom;
    background: var(--c-accent);
    border-radius: 1px;
  }
  @media (prefers-reduced-motion: no-preference) {
    .caret {
      animation: blink 1s steps(1) infinite;
    }
  }
  @keyframes blink {
    50% {
      opacity: 0;
    }
  }
</style>
