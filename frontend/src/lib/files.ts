// Moodle file downloads on the course page: how the downloaded files, the folder and a download
// job are shown. Downloading means opening each file's and folder's page in Moodle, as a click
// would, so nothing here ever starts one: only the confirmation dialog does.

import type { CourseFilesResponse, DownloadJob, MoodleFiles } from './api/types';
import { sentence } from './time';

/** While this course's own download runs, it is asked for its progress this often. */
export const RUNNING_POLL_MS = 2000;
/** While a download for another course runs, the button waits for it this often. */
export const BUSY_POLL_MS = 10_000;
/** After a failed request, the next one waits this long. */
export const RETRY_POLL_MS = 10_000;

/** Longer lists show this many entries until "Show all". */
export const FILES_SHOWN = 10;
export const PROBLEMS_SHOWN = 5;

const plural = (n: number, one: string, many: string): string => `${n} ${n === 1 ? one : many}`;

function decimal(value: number): string {
  return value < 10 ? (Math.round(value * 10) / 10).toFixed(1) : String(Math.round(value));
}

/** "0 kB", "1 kB", "245 kB", "3.4 MB", "120 MB", "2.5 GB" (1 kB = 1000 bytes). */
export function formatSize(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes < 0) return 'Size unknown';
  if (bytes === 0) return '0 kB';
  // A small file never shows as "0 kB", which would read as empty.
  if (bytes < 999_500) return `${Math.max(1, Math.round(bytes / 1000))} kB`;
  if (bytes < 999_500_000) return `${decimal(bytes / 1e6)} MB`;
  return `${decimal(bytes / 1e9)} GB`;
}

// Characters that change how text around them is shown or that cannot be seen: control
// characters, line and paragraph separators, and the bidirectional overrides and isolates with
// which "Rechnung", U+202E, "fdp.exe" would look like "Rechnungexe.pdf".
const HIDDEN =
  // eslint-disable-next-line no-control-regex -- finding control characters is the point
  /[\u0000-\u001f\u007f-\u009f\u061c\u200e\u200f\u2028\u2029\u202a-\u202e\u2066-\u2069]/g;

/**
 * A name or path from the API as plain text that shows every character it contains: invisible
 * ones become "[U+202E]" and the like, so that a name cannot pretend to be another one.
 */
export function visibleText(text: string): string {
  return text.replace(
    HIDDEN,
    (c) => `[U+${(c.codePointAt(0) ?? 0).toString(16).toUpperCase().padStart(4, '0')}]`,
  );
}

/**
 * A file's path (always "/"-separated in the API) the way the folder it is in writes paths:
 * "Übungen\Blatt 1.pdf" below "C:\Users\…", "Übungen/Blatt 1.pdf" below "/home/…".
 */
export function localPath(path: string, folder: string): string {
  const windows = /^[A-Za-z]:\\|^\\\\/.test(folder);
  return windows ? path.split('/').join('\\') : path;
}

export interface FileCounts {
  total: number;
  /** Deleted or moved on this computer. */
  missing: number;
}

export function fileCounts(course: MoodleFiles): FileCounts {
  return {
    total: course.files.length,
    missing: course.files.filter((file) => !file.on_disk).length,
  };
}

/** "40 files downloaded, 1 no longer on this computer" or "No files downloaded yet". */
export function filesSummary(course: MoodleFiles): string {
  const { total, missing } = fileCounts(course);
  if (total === 0) return 'No files downloaded yet';
  const text = `${plural(total, 'file', 'files')} downloaded`;
  return missing > 0 ? `${text}, ${missing} no longer on this computer` : text;
}

/** The first `limit` items unless the list is expanded, and how many are left out. */
export function collapse<T>(
  items: readonly T[],
  limit: number,
  expanded: boolean,
): { shown: readonly T[]; hidden: number } {
  if (expanded || items.length <= limit) return { shown: items, hidden: 0 };
  return { shown: items.slice(0, limit), hidden: items.length - limit };
}

export const isRunning = (job: DownloadJob | null | undefined): job is DownloadJob =>
  job?.state === 'running';

/** A download for another course is running; this course has to wait for it. */
export function busyElsewhere(data: CourseFilesResponse | null, key: string): boolean {
  return data !== null && data.busy_with !== null && data.busy_with !== key;
}

/** Whether "Download files from Moodle…" can start a download now. */
export function canDownload(data: CourseFilesResponse | null, key: string): boolean {
  return (
    data !== null && data.courses.length > 0 && !isRunning(data.job) && !busyElsewhere(data, key)
  );
}

/**
 * When to ask again: soon while this course's download runs, now and then while another
 * course's runs, and not at all otherwise. null: no polling.
 */
export function pollDelay(
  data: CourseFilesResponse | null,
  key: string,
  failed: boolean,
): number | null {
  if (data === null) return null;
  let delay: number | null = null;
  if (isRunning(data.job)) delay = RUNNING_POLL_MS;
  else if (busyElsewhere(data, key)) delay = BUSY_POLL_MS;
  return delay !== null && failed ? Math.max(delay, RETRY_POLL_MS) : delay;
}

/** The download that was running before is over now (or was replaced by another one). */
export function jobEnded(
  before: DownloadJob | null | undefined,
  after: DownloadJob | null | undefined,
): boolean {
  return isRunning(before) && (!isRunning(after) || after.id !== before.id);
}

const TITLE: Record<DownloadJob['state'], string> = {
  running: 'Downloading from Moodle…',
  done: 'Download finished',
  stopped: 'Download stopped',
  failed: 'Download failed',
};

export function jobTitle(job: DownloadJob): string {
  return TITLE[job.state];
}

export interface JobCount {
  label: string;
  value: number;
}

/** The three counters of a job: pages opened in Moodle, files written, files unchanged. */
export function jobCounts(job: DownloadJob): JobCount[] {
  return [
    { label: 'Opened', value: job.opened },
    { label: 'Downloaded', value: job.downloaded },
    { label: 'Unchanged', value: job.unchanged },
  ];
}

/** "Opened 12 pages in Moodle, downloaded 3 files, 5 unchanged." */
export function jobSummary(job: DownloadJob): string {
  if (job.opened === 0 && job.downloaded === 0 && job.unchanged === 0) {
    return job.state === 'running'
      ? 'Nothing opened in Moodle yet.'
      : 'Nothing was opened in Moodle.';
  }
  return (
    `Opened ${plural(job.opened, 'page', 'pages')} in Moodle, ` +
    `downloaded ${plural(job.downloaded, 'file', 'files')}, ${job.unchanged} unchanged.`
  );
}

/** What a screen reader hears when a download starts or ends. */
export function jobAnnouncement(job: DownloadJob): string {
  if (job.state === 'running') return 'Download started.';
  return [`${jobTitle(job)}.`, sentence(job.error ?? ''), jobSummary(job)]
    .filter(Boolean)
    .join(' ');
}

export interface Failure {
  title: string;
  /** What the status means, after JKU Hub's own message. */
  note: string;
}

/** Why a download did not start: 400 no confirmation, 404 no Moodle course, 409 one is running. */
export function downloadFailure(status: number | null): Failure {
  const title = 'Not started.';
  if (status === 409) {
    return {
      title,
      note: 'Only one download runs at a time: wait until it has finished, or stop it.',
    };
  }
  if (status === 404) {
    return {
      title,
      note: 'JKU Hub knows no Moodle course for this course. It may appear after the next sync.',
    };
  }
  if (status === 400) {
    return { title, note: 'JKU Hub did not get the confirmation. Nothing was opened in Moodle.' };
  }
  // Anything else: whether it started is not known for sure; the refresh after it shows it.
  return { title, note: '' };
}

/** Why a stop did not get through: 404 or 409 most likely mean that nothing is running. */
export function stopFailure(status: number | null): Failure {
  if (status === 409 || status === 404) {
    return { title: 'Nothing to stop.', note: 'The download may have ended already.' };
  }
  return { title: 'Not stopped.', note: 'The download goes on.' };
}
