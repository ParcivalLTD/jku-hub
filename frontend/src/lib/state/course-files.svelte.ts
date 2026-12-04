import { api, ApiError, errorMessage, isSilent } from '../api/client';
import type { CourseFilesResponse, DownloadJob } from '../api/types';
import {
  downloadFailure,
  isRunning,
  jobAnnouncement,
  jobEnded,
  pollDelay,
  stopFailure,
  type Failure,
} from '../files';
import { MINUTE } from '../time';
import { Resource } from './resource.svelte';

export interface FilesDeps {
  load: (key: string, signal: AbortSignal) => Promise<CourseFilesResponse>;
  download: (key: string, again: boolean) => Promise<{ job: DownloadJob }>;
  stop: () => Promise<void>;
  /** Whether the page can be seen. */
  visible: () => boolean;
  /** Calls `handler` whenever the page is shown or hidden; returns how to stop that. */
  watchVisibility: (handler: () => void) => () => void;
}

const browser: FilesDeps = {
  load: (key, signal) => api.courseFiles(key, signal),
  download: (key, again) => api.downloadFiles(key, again),
  stop: () => api.stopDownload(),
  visible: () => document.visibilityState !== 'hidden',
  watchVisibility: (handler) => {
    document.addEventListener('visibilitychange', handler);
    return () => document.removeEventListener('visibilitychange', handler);
  },
};

export interface ActionError extends Failure {
  /** What JKU Hub said. */
  message: string;
}

/**
 * The downloaded Moodle files of one course and its download job. Asks for the job's progress
 * only while a download runs and the page can be seen; nothing is ever sent by itself: a
 * download starts only through `download`, which only the confirmation dialog calls.
 */
export class CourseFiles {
  readonly key: string;
  readonly resource = new Resource<CourseFilesResponse>();

  starting = $state(false);
  stopping = $state(false);
  /** Why the last download did not start. */
  startError = $state.raw<ActionError | null>(null);
  stopError = $state.raw<ActionError | null>(null);
  /** The job a stop was sent for: it ends after the current file. */
  stopSentFor = $state<number | null>(null);
  /** For screen readers: that a download started or ended, and how. */
  announcement = $state('');

  readonly #deps: FilesDeps;
  #timer: ReturnType<typeof setTimeout> | null = null;
  #active = false;
  /** Grows with every refresh, so that an older one that ends late changes nothing. */
  #run = 0;

  constructor(key: string, deps: FilesDeps = browser) {
    this.key = key;
    this.#deps = deps;
  }

  /** Loads the files and watches the page's visibility. Returns how to stop everything. */
  start(): () => void {
    this.#active = true;
    const unwatch = this.#deps.watchVisibility(() => {
      if (!this.#deps.visible()) {
        this.#clearTimer();
        return;
      }
      const at = this.resource.loadedAt;
      const polling = pollDelay(this.resource.data, this.key, false) !== null;
      if (polling || at === null || Date.now() - at > MINUTE) void this.refresh();
    });
    void this.refresh();
    return () => {
      this.#active = false;
      this.#run += 1;
      unwatch();
      this.#clearTimer();
      this.resource.cancel();
    };
  }

  async refresh(): Promise<void> {
    this.#clearTimer();
    const run = ++this.#run;
    const before = this.resource.data?.job;
    const after = await this.#load();
    if (run !== this.#run) return;
    if (after && jobEnded(before, after.job)) {
      this.stopSentFor = null;
      if (after.job) this.announcement = jobAnnouncement(after.job);
      // The list and the job may have been read a moment apart: the list once more, now that
      // the job is over.
      await this.#load();
      if (run !== this.#run) return;
    }
    this.#schedule();
  }

  /** Starts a download. Only the confirmation dialog calls this. */
  async download(again: boolean): Promise<boolean> {
    if (this.starting) return false;
    this.starting = true;
    this.startError = null;
    this.stopError = null;
    try {
      const { job } = await this.#deps.download(this.key, again);
      // An answer still on its way would show the time before the download.
      this.#run += 1;
      this.resource.cancel();
      const data = this.resource.data;
      if (data) this.resource.data = { ...data, job, busy_with: null };
      this.announcement = jobAnnouncement(job);
      if (isRunning(job)) this.#schedule();
      else void this.refresh();
      return true;
    } catch (error) {
      if (isSilent(error)) return false;
      const status = error instanceof ApiError ? error.status : null;
      this.startError = { ...downloadFailure(status), message: errorMessage(error) };
      // Show how things are now: one may be running already, or this one may have started
      // although its answer was lost.
      void this.refresh();
      return false;
    } finally {
      this.starting = false;
    }
  }

  /** The running download stops after the current file. */
  async stop(): Promise<void> {
    if (this.stopping) return;
    const job = this.resource.data?.job;
    this.stopping = true;
    this.stopError = null;
    try {
      await this.#deps.stop();
      if (isRunning(job)) this.stopSentFor = job.id;
    } catch (error) {
      if (isSilent(error)) return;
      const status = error instanceof ApiError ? error.status : null;
      this.stopError = { ...stopFailure(status), message: errorMessage(error) };
    } finally {
      this.stopping = false;
    }
    await this.refresh();
  }

  clearStartError(): void {
    this.startError = null;
  }

  #load(): Promise<CourseFilesResponse | null> {
    return this.resource.load((signal) => this.#deps.load(this.key, signal));
  }

  #schedule(): void {
    this.#clearTimer();
    if (!this.#active || !this.#deps.visible()) return;
    const delay = pollDelay(this.resource.data, this.key, this.resource.error !== null);
    if (delay === null) return;
    this.#timer = setTimeout(() => void this.refresh(), delay);
  }

  #clearTimer(): void {
    if (this.#timer) clearTimeout(this.#timer);
    this.#timer = null;
  }
}
