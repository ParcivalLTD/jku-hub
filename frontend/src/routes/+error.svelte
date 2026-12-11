<script lang="ts">
  import { resolve } from '$app/paths';
  import { page } from '$app/state';

  const notFound = $derived(page.status === 404);
</script>

<svelte:head><title>{notFound ? 'Not found' : 'Error'} · JKU Hub</title></svelte:head>

<main class="mx-auto max-w-lg space-y-3 px-4 py-16">
  <h1 class="text-xl font-semibold">
    {notFound ? 'This page does not exist.' : 'Something went wrong.'}
  </h1>
  <p class="text-soft">{notFound ? page.url.pathname : (page.error?.message ?? '')}</p>
  <p><a class="link" href={resolve('/(app)/today')}>Go to Today</a></p>
</main>
