<script lang="ts">
  import { resolve } from '$app/paths';
  import { page } from '$app/state';
  import Icon from './Icon.svelte';
  import {
    activeIndex,
    currentOf,
    MORE_NAV,
    SETTINGS,
    TABS,
    TOOLS,
    type Current,
    type NavItem,
  } from './shell.ts';

  interface Props {
    moreOpen: boolean;
    onmore: () => void;
  }
  let { moreOpen, onmore }: Props = $props();

  /** A saved chat counts as below Ask. */
  function currentOfItem(item: NavItem): Current {
    const current = currentOf(page.url.pathname, resolve(item.path));
    if (current || item.path !== '/(app)') return current;
    return page.route.id === '/(app)/chat/[id]' ? 'true' : undefined;
  }

  const currents = $derived(TABS.map(currentOfItem));
  /** The places under More: More is "true" on any of their pages. */
  const moreCurrent = $derived<Current>(
    [...MORE_NAV, ...TOOLS, SETTINGS].some((item) => currentOfItem(item)) ? 'true' : undefined,
  );
  const active = $derived.by(() => {
    const index = activeIndex(currents);
    if (index >= 0) return index;
    return moreCurrent ? TABS.length : -1;
  });
</script>

<nav
  aria-label="Main"
  class="glass fixed right-4 bottom-[calc(16px+env(safe-area-inset-bottom,0px))] left-4 z-30 h-[68px] rounded-[34px] p-1.5"
>
  <span
    class="tab-pill"
    style:transform="translateX({Math.max(active, 0) * 100}%)"
    style:opacity={active >= 0 ? 1 : 0}
    aria-hidden="true"
  ></span>
  <ul class="relative grid h-full grid-cols-5">
    {#each TABS as item, i (item.path)}
      <li>
        <a
          href={resolve(item.path)}
          aria-current={currents[i]}
          class={['tab', currents[i] ? 'text-accent' : 'text-soft']}
        >
          <Icon name={item.icon} size="22px" />
          <span>{item.label}</span>
        </a>
      </li>
    {/each}
    <li>
      <button
        type="button"
        class={['tab w-full', moreCurrent || moreOpen ? 'text-accent' : 'text-soft']}
        aria-current={moreCurrent}
        aria-haspopup="dialog"
        aria-expanded={moreOpen}
        aria-controls="more-sheet"
        onclick={onmore}
      >
        <Icon name="dots" size="22px" />
        <span>More</span>
      </button>
    </li>
  </ul>
</nav>

<style>
  .tab {
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 2px;
    height: 100%;
    min-height: 44px;
    border-radius: 28px;
    font-size: 11px;
    font-weight: 600;
    line-height: 1.1;
    transition: color 160ms ease;
  }

  .tab:focus-visible {
    border-radius: 28px;
    outline-offset: -2px;
  }

  /* One fifth of the bar, sliding under the current tab with a slight overshoot. */
  .tab-pill {
    position: absolute;
    top: 6px;
    bottom: 6px;
    left: 6px;
    width: calc((100% - 12px) / 5);
    border-radius: 28px;
    background: var(--c-accent-wash);
    pointer-events: none;
    transition:
      transform 320ms cubic-bezier(0.34, 1.36, 0.64, 1),
      opacity 160ms ease;
  }

  @media (prefers-reduced-motion: reduce) {
    .tab-pill {
      transition: none;
    }
  }
</style>
