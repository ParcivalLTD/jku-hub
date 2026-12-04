<script lang="ts">
  import { onMount } from 'svelte';
  import { api } from '#lib/api/client.ts';
  import type { Settings } from '#lib/api/types.ts';
  import { PLAN_LABEL, planFailure, planText } from '#lib/settings.ts';
  import { clock } from '#lib/state/clock.svelte.ts';
  import { reloadWhenStale } from '#lib/state/reload.svelte.ts';
  import { Resource } from '#lib/state/resource.svelte.ts';
  import { weeklyPlanner } from '#lib/state/weekly-plan.svelte.ts';
  import { formatDateTime, formatWeekSpan, isDateKey, mondayOf } from '#lib/time.ts';
  import ErrorNotice from './ErrorNotice.svelte';
  import Icon from './Icon.svelte';

  // Nothing at all is shown while the settings load, after a failure, or when AI is off.
  const settings = new Resource<Settings>();
  const ai = $derived(settings.data?.ai.enabled ? settings.data.ai : null);
  const plan = $derived(weeklyPlanner.plan);
  const failure = $derived(planFailure(weeklyPlanner.errorStatus));

  let announcement = $state('');

  async function generate(): Promise<void> {
    announcement = 'Planning your week. A local model can take a minute.';
    await weeklyPlanner.generate(mondayOf(clock.today));
    if (weeklyPlanner.error) announcement = '';
    else if (!weeklyPlanner.busy && weeklyPlanner.plan) announcement = 'Your week plan is ready.';
  }

  function cancel(): void {
    weeklyPlanner.cancel();
    announcement = 'Stopped planning.';
  }

  function load(): void {
    void settings.load((signal) => api.settings(signal));
  }

  reloadWhenStale(load, () => settings.loadedAt);
  onMount(() => {
    load();
    return () => settings.cancel();
  });
</script>

{#if ai}
  <section aria-labelledby="week-plan">
    <h2 id="week-plan" class="mb-1.5 font-semibold">Week plan</h2>
    <div class="card space-y-3 px-4 py-3">
      <p role="status" class="sr-only">{announcement}</p>
      {#if !plan}
        <p class="text-soft">
          A suggestion for when to work on what this week, from your classes and deadlines.
        </p>
      {/if}
      {#if ai.reachable === false && !weeklyPlanner.busy}
        <p class="text-sm text-warn">The local model could not be reached when last checked.</p>
      {/if}
      <div class="flex flex-wrap items-center gap-2">
        <button
          type="button"
          class="btn btn-primary"
          disabled={weeklyPlanner.busy}
          onclick={generate}
        >
          <Icon name={weeklyPlanner.busy ? 'sync' : 'spark'} spin={weeklyPlanner.busy} />
          {weeklyPlanner.busy ? 'Planning…' : plan ? 'Plan my week again' : 'Plan my week'}
        </button>
        {#if weeklyPlanner.busy}
          <button type="button" class="btn" onclick={cancel}>Stop</button>
          <span class="text-sm text-faint">A local model can take a minute.</span>
        {/if}
      </div>
      {#if weeklyPlanner.error}
        <ErrorNotice
          title={failure.title}
          message={weeklyPlanner.error}
          note={failure.note}
          onretry={generate}
          busy={weeklyPlanner.busy}
        />
      {/if}
      {#if plan}
        <article aria-labelledby="week-plan-label" class="space-y-2 border-t border-line pt-3">
          <p id="week-plan-label" class="flex items-center gap-1.5 text-sm font-semibold text-warn">
            <Icon name="alert" />{PLAN_LABEL}
          </p>
          <p class="text-sm wrap-anywhere text-faint">
            {[
              isDateKey(plan.week_start) ? `Week of ${formatWeekSpan(plan.week_start)}` : null,
              plan.model.trim() || null,
              `made ${formatDateTime(plan.generated_at, clock.today)}`,
            ]
              .filter(Boolean)
              .join(' · ')}
          </p>
          <!-- Plain text with its line breaks: never HTML, never Markdown. -->
          <div class="whitespace-pre-wrap wrap-anywhere">{planText(plan.text)}</div>
        </article>
      {/if}
      <p class="text-sm text-faint">
        Uses only the local model on the computer running JKU Hub. Nothing is sent elsewhere.
      </p>
    </div>
  </section>
{/if}
