<script lang="ts">
  import '@fontsource-variable/inter';
  import '../app.css';
  import { goto } from '$app/navigation';
  import { resolve } from '$app/paths';
  import { page } from '$app/state';
  import { onMount } from 'svelte';
  import {
    setAnswerHandler,
    setServerDateHandler,
    setUnauthorizedHandler,
  } from '#lib/api/client.ts';
  import { forgetSavedData } from '#lib/pwa.ts';
  import { startSheen } from '#lib/sheen.ts';
  import { clock } from '#lib/state/clock.svelte.ts';
  import { offline } from '#lib/state/offline.svelte.ts';
  import { startServiceWorker } from '#lib/state/pwa.svelte.ts';
  import { theme } from '#lib/state/theme.svelte.ts';
  import type { LayoutProps } from './$types';

  let { children }: LayoutProps = $props();

  // Several requests may answer 401 at once; only the first one redirects.
  let redirecting = false;
  setUnauthorizedHandler(() => {
    // The session is gone: so is everything kept for offline reading.
    void forgetSavedData();
    if (redirecting || page.url.pathname === resolve('/login')) return;
    redirecting = true;
    const next = encodeURIComponent(page.url.pathname + page.url.search);
    void goto(resolve(`/login?next=${next}`)).finally(() => {
      redirecting = false;
    });
  });

  setServerDateHandler((date) => clock.syncRoughly(date));
  setAnswerHandler((info) => offline.note(info));

  onMount(() => theme.start());
  onMount(() => startSheen());
  onMount(() => startServiceWorker());
</script>

{@render children()}
