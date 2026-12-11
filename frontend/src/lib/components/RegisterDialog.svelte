<script lang="ts">
  import type { Exam } from '#lib/api/types.ts';
  import { examTime } from '#lib/exams.ts';
  import { KUSSS_EXAMS_URL } from '#lib/links.ts';
  import { clock } from '#lib/state/clock.svelte.ts';
  import Dialog from './Dialog.svelte';
  import Icon from './Icon.svelte';

  interface Props {
    exam: Exam | null;
    onclose: () => void;
  }
  let { exam, onclose }: Props = $props();
</script>

{#snippet footer()}
  <!-- eslint-disable svelte/no-navigation-without-resolve -- leaves the app -->
  <a
    href={KUSSS_EXAMS_URL}
    class="btn btn-primary"
    target="_blank"
    rel="noopener noreferrer"
    onclick={() => setTimeout(onclose)}
  >
    Open KUSSS <Icon name="external" /><span class="sr-only"> (opens in a new tab)</span>
  </a>
  <!-- eslint-enable svelte/no-navigation-without-resolve -->
  <button type="button" class="btn" onclick={onclose}>Cancel</button>
{/snippet}

<Dialog open={exam !== null} title="Register or unregister in KUSSS" {onclose} {footer}>
  {#if exam}
    <div class="space-y-2">
      <p>
        <strong class="font-semibold">JKU Hub does not register or unregister you.</strong>
        It only opens the official KUSSS page in a new tab. Find the exam there and do it yourself.
      </p>
      <p class="rounded-xl bg-sunken px-4 py-2.5">
        <span class="block font-medium wrap-anywhere">{exam.title}</span>
        <span class="block text-sm text-soft tabular-nums">
          {[exam.lva_nr && `LVA ${exam.lva_nr}`, examTime(exam, clock.today)]
            .filter(Boolean)
            .join(' · ')}
        </span>
      </p>
      <p class="text-sm text-faint">The state shown here changes with the next sync.</p>
    </div>
  {/if}
</Dialog>
