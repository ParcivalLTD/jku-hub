<script lang="ts">
  import type { PlanCourse } from '#lib/api/types.ts';
  import { formatEcts, formatNumber } from '#lib/grades.ts';
  import { courseLabel, LOCAL_PLAN, OFFER_UNKNOWN, type TermChoice } from '#lib/planner.ts';
  import Dialog from './Dialog.svelte';
  import ErrorNotice from './ErrorNotice.svelte';
  import Icon from './Icon.svelte';

  interface Props {
    course: PlanCourse | null;
    /** The term it is planned for now; null when it is not planned yet. */
    plannedFor: string | null;
    choices: TermChoice[];
    /** The term that is being saved. */
    saving: string | null;
    error: string | null;
    onchoose: (term: string) => void;
    onclose: () => void;
  }
  let { course, plannedFor, choices, saving, error, onchoose, onclose }: Props = $props();

  const groupId = $props.id();
</script>

{#snippet footer()}
  <button type="button" class="btn" onclick={onclose}>Cancel</button>
{/snippet}

<Dialog
  open={course !== null}
  title={plannedFor ? 'Move to another term' : 'Plan for a term'}
  {onclose}
  {footer}
>
  {#if course}
    <div class="space-y-3">
      <p class="rounded-lg bg-sunken px-3 py-2">
        <span class="block font-medium wrap-anywhere">{courseLabel(course)}</span>
        <span class="block text-sm text-soft tabular-nums">
          {formatEcts(course.ects)}{plannedFor ? ` · planned for ${plannedFor}` : ''}
        </span>
      </p>
      <p class="flex gap-2 text-sm text-soft">
        <span class="pt-0.5 text-faint"><Icon name="info" /></span>
        <span><strong class="font-semibold text-ink">{LOCAL_PLAN}</strong> {OFFER_UNKNOWN}</span>
      </p>
      {#if error}
        <ErrorNotice title="The plan was not changed." message={error} />
      {/if}
      <div role="group" aria-labelledby={groupId}>
        <p id={groupId} class="mb-1.5 text-sm font-medium">
          {plannedFor ? 'Move to' : 'Plan for'}
        </p>
        <ul class="grid gap-1.5 sm:grid-cols-2">
          {#each choices as choice (choice.term)}
            <li>
              <button
                type="button"
                class="btn h-auto w-full justify-between py-1.5 text-left whitespace-normal"
                disabled={choice.current || saving !== null}
                onclick={() => onchoose(choice.term)}
              >
                <span class="min-w-0">
                  <span class="block font-semibold">{choice.term}</span>
                  <span class="block text-xs font-normal text-faint">{choice.name}</span>
                </span>
                <span class="text-xs font-normal text-soft tabular-nums">
                  {#if saving === choice.term}
                    Saving…
                  {:else if choice.current}
                    Planned here
                  {:else}
                    {formatNumber(choice.ects)} ECTS planned
                  {/if}
                </span>
              </button>
            </li>
          {/each}
        </ul>
      </div>
    </div>
  {/if}
</Dialog>
