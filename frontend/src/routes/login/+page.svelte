<script lang="ts">
  import { goto } from '$app/navigation';
  import { page } from '$app/state';
  import { onMount } from 'svelte';
  import { api, ApiError, errorMessage } from '#lib/api/client.ts';
  import type { SessionInfo } from '#lib/api/types.ts';
  import ErrorNotice from '#lib/components/ErrorNotice.svelte';
  import Skeleton from '#lib/components/Skeleton.svelte';
  import { safeNext } from '#lib/links.ts';
  import { forgetSavedData } from '#lib/pwa.ts';
  import { Resource } from '#lib/state/resource.svelte.ts';
  import { sentence } from '#lib/time.ts';

  const session = new Resource<SessionInfo>();
  let password = $state('');
  let sending = $state(false);
  let failure = $state<string | null>(null);
  let input = $state<HTMLInputElement>();

  async function enter(): Promise<void> {
    // safeNext only lets paths inside this app through.
    // eslint-disable-next-line svelte/no-navigation-without-resolve
    await goto(safeNext(page.url.searchParams.get('next')), { replace: true });
  }

  async function check(): Promise<void> {
    const info = await session.load(() => api.session());
    if (info?.authenticated) await enter();
  }

  async function submit(event: SubmitEvent): Promise<void> {
    event.preventDefault();
    if (sending) return;
    if (!password) {
      failure = 'Enter your password.';
      input?.focus();
      return;
    }
    sending = true;
    failure = null;
    try {
      await api.login(password);
      await enter();
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        failure = 'Wrong password.';
      } else {
        failure = sentence(errorMessage(error));
      }
      input?.select();
    } finally {
      sending = false;
    }
  }

  onMount(() => {
    // Nothing kept for offline reading may outlive a session.
    void forgetSavedData();
    void check();
  });
  $effect(() => input?.focus());
</script>

<svelte:head><title>Log in · JKU Hub</title></svelte:head>

<main class="mx-auto flex min-h-dvh max-w-sm flex-col justify-center gap-4 px-4 py-10">
  <h1 class="text-2xl font-semibold">JKU Hub</h1>

  {#if session.error}
    <ErrorNotice
      title="Login is not available."
      message={session.error}
      onretry={check}
      busy={session.pending}
    />
  {:else if !session.data}
    <div class="card"><Skeleton lines={2} label="Checking session…" /></div>
  {:else if !session.data.password_set}
    <div class="card space-y-3 p-4">
      <p>
        Set a UI password first:
        <code class="rounded bg-sunken px-1.5 py-0.5 font-mono text-sm whitespace-nowrap">
          jku-hub set-ui-password
        </code>
      </p>
      <p class="text-sm text-soft">
        Run this in a terminal on the machine running JKU Hub, then check again.
      </p>
      <button type="button" class="btn" onclick={check} disabled={session.pending}>
        {session.pending ? 'Checking…' : 'Check again'}
      </button>
    </div>
  {:else}
    <form class="card space-y-3 p-4" onsubmit={submit} novalidate>
      <div class="space-y-1">
        <label class="block text-sm font-medium" for="password">Password</label>
        <input
          bind:this={input}
          bind:value={password}
          id="password"
          name="password"
          type="password"
          autocomplete="current-password"
          required
          class="field w-full"
          aria-invalid={failure !== null}
          aria-describedby="password-help{failure ? ' password-error' : ''}"
        />
        <p id="password-help" class="text-sm text-faint">
          Your JKU Hub password, not your JKU password.
        </p>
      </div>
      <div role="alert">
        {#if failure}<p id="password-error" class="text-sm font-medium text-bad">{failure}</p>{/if}
      </div>
      <button type="submit" class="btn btn-primary w-full" disabled={sending}>
        {sending ? 'Logging in…' : 'Log in'}
      </button>
    </form>
  {/if}
</main>
