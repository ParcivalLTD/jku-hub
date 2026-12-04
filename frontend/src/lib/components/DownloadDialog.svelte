<script lang="ts">
  import { visibleText } from '#lib/files.ts';
  import type { ActionError } from '#lib/state/course-files.svelte.ts';
  import Dialog from './Dialog.svelte';
  import ErrorNotice from './ErrorNotice.svelte';
  import Icon from './Icon.svelte';

  interface Props {
    open: boolean;
    /** Where the files go: the folder of each Moodle course of this course. */
    folders: readonly string[];
    /** The request is on its way. */
    starting: boolean;
    /** Why the last request did not start a download. */
    error: ActionError | null;
    /** Why no download can start now, or null. */
    blocked: string | null;
    /** "Also open files downloaded before": off whenever the dialog opens. */
    again: boolean;
    ondownload: (again: boolean) => void;
    onclose: () => void;
  }
  let {
    open,
    folders,
    starting,
    error,
    blocked,
    again = $bindable(),
    ondownload,
    onclose,
  }: Props = $props();
</script>

{#snippet footer()}
  <button
    type="button"
    class="btn btn-primary"
    disabled={starting || blocked !== null}
    onclick={() => ondownload(again)}
  >
    <Icon name="download" />{starting ? 'Starting…' : 'Download'}
  </button>
  <button type="button" class="btn" onclick={onclose}>Cancel</button>
{/snippet}

<Dialog {open} title="Download files from Moodle?" {onclose} {footer}>
  <div class="space-y-2.5">
    <p>
      <strong class="font-semibold">
        JKU Hub opens the page of each file and folder of this course in Moodle, as a click would.
      </strong>
      For each one, Moodle:
    </p>
    <ul class="list-disc space-y-0.5 pl-5">
      <li>records it as <strong class="font-semibold">viewed</strong>, which lecturers can see,</li>
      <li>may tick it “done” where its completion is “view”,</li>
      <li>updates your last access to the course.</li>
    </ul>
    <div>
      <p>Files are saved to:</p>
      <ul class="mt-1 space-y-1">
        {#each folders as folder, i (i)}
          <li>
            <code
              class="block rounded bg-sunken px-2 py-1 font-mono text-[0.85em] wrap-anywhere select-all"
            >
              {visibleText(folder)}
            </code>
          </li>
        {:else}
          <li class="text-soft">this course’s folder on the computer running JKU Hub.</li>
        {/each}
      </ul>
    </div>
    <p>Nothing is uploaded or submitted.</p>
    <label class="flex items-start gap-2 rounded-lg border border-line px-3 py-2">
      <input type="checkbox" class="mt-1 shrink-0" bind:checked={again} disabled={starting} />
      <span>
        Also open files downloaded before (to get changed versions)
        <span class="block text-sm text-soft">
          {again
            ? 'Every file and folder is opened again, and counts as viewed again.'
            : 'Only files and folders never downloaded before are opened.'}
        </span>
      </span>
    </label>
    {#if blocked}
      <p class="flex gap-2 rounded-lg bg-warn-wash px-3 py-2 text-sm">
        <span class="pt-0.5 text-warn"><Icon name="info" /></span>{blocked}
      </p>
    {/if}
    {#if error}
      <ErrorNotice title={error.title} message={error.message} note={error.note} />
    {/if}
  </div>
</Dialog>
