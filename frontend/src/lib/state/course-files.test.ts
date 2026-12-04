import { afterEach, beforeEach, describe, expect, it, vi, type Mock } from 'vitest';
import { ApiError } from '../api/client';
import type { CourseFilesResponse, DownloadJob } from '../api/types';
import { BUSY_POLL_MS, RETRY_POLL_MS, RUNNING_POLL_MS } from '../files';
import { CourseFiles, type FilesDeps } from './course-files.svelte';

const KEY = '2030W-999.001';
const OTHER = '2030W-999.002';

const job = (fields: Partial<DownloadJob> = {}): DownloadJob => ({
  id: 7,
  course_key: KEY,
  state: 'running',
  started_at: '2030-11-27T10:00:00+01:00',
  finished_at: null,
  opened: 0,
  downloaded: 0,
  unchanged: 0,
  current: null,
  problems: [],
  error: null,
  ...fields,
});

const answer = (fields: Partial<CourseFilesResponse> = {}): CourseFilesResponse => ({
  courses: [{ moodle_course_id: 1, name: 'Algo', folder: 'C:\\Uni\\Algo', files: [] }],
  job: null,
  busy_with: null,
  ...fields,
});

let visible: boolean;
let onVisibility: () => void;
let deps: FilesDeps & {
  load: Mock<FilesDeps['load']>;
  download: Mock<FilesDeps['download']>;
  stop: Mock<FilesDeps['stop']>;
};

function setup(...answers: CourseFilesResponse[]): CourseFiles {
  for (const a of answers) deps.load.mockResolvedValueOnce(a);
  return new CourseFiles(KEY, deps);
}

/** Lets pending promises settle without moving the clock. */
const flush = () => vi.advanceTimersByTimeAsync(0);

function setVisible(value: boolean): void {
  visible = value;
  onVisibility();
}

beforeEach(() => {
  vi.useFakeTimers();
  visible = true;
  onVisibility = () => {};
  deps = {
    load: vi.fn<FilesDeps['load']>(),
    download: vi.fn<FilesDeps['download']>(),
    stop: vi.fn<FilesDeps['stop']>(),
    visible: () => visible,
    watchVisibility: (handler) => {
      onVisibility = handler;
      return () => {
        onVisibility = () => {};
      };
    },
  };
});

afterEach(() => {
  vi.useRealTimers();
});

describe('loading', () => {
  it('loads the files of its course once and does not poll when nothing runs', async () => {
    const files = setup(answer());
    const stop = files.start();
    await flush();
    expect(deps.load).toHaveBeenCalledOnce();
    expect(deps.load.mock.calls[0]?.[0]).toBe(KEY);
    expect(files.resource.data).toEqual(answer());
    await vi.advanceTimersByTimeAsync(60_000);
    expect(deps.load).toHaveBeenCalledOnce();
    stop();
  });

  it('never sends anything by itself', async () => {
    deps.load.mockResolvedValue(answer({ job: job() }));
    const files = new CourseFiles(KEY, deps);
    const stop = files.start();
    await vi.advanceTimersByTimeAsync(20_000);
    expect(deps.download).not.toHaveBeenCalled();
    expect(deps.stop).not.toHaveBeenCalled();
    stop();
  });
});

describe('polling', () => {
  it('asks every 2 s while the download runs, stops when it ends, then loads the list again', async () => {
    const done = job({ state: 'done', opened: 3, downloaded: 2 });
    const files = setup(
      answer({ job: job() }),
      answer({ job: job({ opened: 1 }) }),
      answer({ job: done }),
      answer({
        job: done,
        courses: [{ moodle_course_id: 1, name: 'after', folder: 'C:\\Uni\\Algo', files: [] }],
      }),
    );
    const stop = files.start();
    await flush();
    expect(deps.load).toHaveBeenCalledTimes(1);
    await vi.advanceTimersByTimeAsync(RUNNING_POLL_MS - 1);
    expect(deps.load).toHaveBeenCalledTimes(1);
    await vi.advanceTimersByTimeAsync(1);
    expect(deps.load).toHaveBeenCalledTimes(2);
    expect(files.resource.data?.job?.opened).toBe(1);
    await vi.advanceTimersByTimeAsync(RUNNING_POLL_MS);
    // The answer that says "done", and right after it the list once more.
    expect(deps.load).toHaveBeenCalledTimes(4);
    expect(files.resource.data?.courses[0]?.name).toBe('after');
    expect(files.announcement).toBe(
      'Download finished. Opened 3 pages in Moodle, downloaded 2 files, 0 unchanged.',
    );
    await vi.advanceTimersByTimeAsync(60_000);
    expect(deps.load).toHaveBeenCalledTimes(4);
    stop();
  });

  it('does not poll while the page is hidden, and catches up when it is shown', async () => {
    deps.load.mockResolvedValue(answer({ job: job() }));
    const files = new CourseFiles(KEY, deps);
    const stop = files.start();
    await flush();
    setVisible(false);
    await vi.advanceTimersByTimeAsync(30_000);
    expect(deps.load).toHaveBeenCalledOnce();
    setVisible(true);
    await flush();
    expect(deps.load).toHaveBeenCalledTimes(2);
    await vi.advanceTimersByTimeAsync(RUNNING_POLL_MS);
    expect(deps.load).toHaveBeenCalledTimes(3);
    stop();
  });

  it('does not start polling from a hidden page', async () => {
    visible = false;
    deps.load.mockResolvedValue(answer({ job: job() }));
    const stop = new CourseFiles(KEY, deps).start();
    await vi.advanceTimersByTimeAsync(30_000);
    expect(deps.load).toHaveBeenCalledOnce();
    stop();
  });

  it('does not load again when shown with fresh data and nothing running', async () => {
    const files = setup(answer());
    const stop = files.start();
    await flush();
    setVisible(false);
    setVisible(true);
    await flush();
    expect(deps.load).toHaveBeenCalledOnce();
    stop();
  });

  it('stops polling when the page is left', async () => {
    deps.load.mockResolvedValue(answer({ job: job() }));
    const stop = new CourseFiles(KEY, deps).start();
    await flush();
    stop();
    await vi.advanceTimersByTimeAsync(30_000);
    expect(deps.load).toHaveBeenCalledOnce();
  });

  it('waits for a download of another course, more slowly', async () => {
    deps.load.mockResolvedValue(answer({ busy_with: OTHER }));
    const files = new CourseFiles(KEY, deps);
    const stop = files.start();
    await vi.advanceTimersByTimeAsync(RUNNING_POLL_MS * 2);
    expect(deps.load).toHaveBeenCalledOnce();
    await vi.advanceTimersByTimeAsync(BUSY_POLL_MS);
    expect(deps.load).toHaveBeenCalledTimes(2);
    stop();
  });

  it('keeps the data after a failed poll and tries again later', async () => {
    deps.load
      .mockResolvedValueOnce(answer({ job: job() }))
      .mockRejectedValueOnce(new ApiError('Cannot reach JKU Hub. Is the backend running?', 0))
      .mockResolvedValue(answer({ job: job({ opened: 4 }) }));
    const files = new CourseFiles(KEY, deps);
    const stop = files.start();
    await flush();
    await vi.advanceTimersByTimeAsync(RUNNING_POLL_MS);
    expect(files.resource.error).toBe('Cannot reach JKU Hub. Is the backend running?');
    expect(files.resource.data?.job?.state).toBe('running');
    await vi.advanceTimersByTimeAsync(RETRY_POLL_MS - 1);
    expect(deps.load).toHaveBeenCalledTimes(2);
    await vi.advanceTimersByTimeAsync(1);
    expect(deps.load).toHaveBeenCalledTimes(3);
    expect(files.resource.error).toBeNull();
    expect(files.resource.data?.job?.opened).toBe(4);
    stop();
  });
});

describe('download', () => {
  it('sends the choice, shows the job at once and polls it', async () => {
    const files = setup(answer({ job: job({ id: 3, state: 'done' }) }));
    const stop = files.start();
    await flush();
    deps.download.mockResolvedValueOnce({ job: job({ id: 4 }) });
    deps.load.mockResolvedValue(answer({ job: job({ id: 4, opened: 1 }) }));
    expect(await files.download(true)).toBe(true);
    expect(deps.download).toHaveBeenCalledExactlyOnceWith(KEY, true);
    expect(files.resource.data?.job?.id).toBe(4);
    expect(files.announcement).toBe('Download started.');
    expect(deps.load).toHaveBeenCalledOnce();
    await vi.advanceTimersByTimeAsync(RUNNING_POLL_MS);
    expect(deps.load).toHaveBeenCalledTimes(2);
    stop();
  });

  it('clears the busy course once its own download started', async () => {
    const files = setup(answer({ busy_with: OTHER }));
    const stop = files.start();
    await flush();
    deps.download.mockResolvedValueOnce({ job: job() });
    await files.download(false);
    expect(deps.download).toHaveBeenCalledWith(KEY, false);
    expect(files.resource.data?.busy_with).toBeNull();
    stop();
  });

  it.each([
    [409, 'a download is already running', 'Only one download runs at a time'],
    [404, 'no Moodle course for this course', 'knows no Moodle course'],
    [400, 'confirm must be true', 'did not get the confirmation'],
  ])('explains a %s and shows how things are now', async (status, detail, note) => {
    const files = setup(answer());
    const stop = files.start();
    await flush();
    deps.download.mockRejectedValueOnce(new ApiError(detail, status));
    deps.load.mockResolvedValue(answer({ busy_with: OTHER }));
    expect(await files.download(false)).toBe(false);
    expect(files.startError).toMatchObject({ title: 'Not started.', message: detail });
    expect(files.startError?.note).toContain(note);
    await flush();
    expect(deps.load).toHaveBeenCalledTimes(2);
    expect(files.resource.data?.busy_with).toBe(OTHER);
    // It is never sent again by itself.
    await vi.advanceTimersByTimeAsync(60_000);
    expect(deps.download).toHaveBeenCalledOnce();
    files.clearStartError();
    expect(files.startError).toBeNull();
    stop();
  });

  it('stays silent on a 401, which leads to the login', async () => {
    const files = setup(answer());
    const stop = files.start();
    await flush();
    deps.download.mockRejectedValueOnce(new ApiError('not authenticated', 401));
    expect(await files.download(false)).toBe(false);
    expect(files.startError).toBeNull();
    stop();
  });

  it('sends one request even when asked twice at once', async () => {
    const files = setup(answer());
    const stop = files.start();
    await flush();
    deps.download.mockResolvedValueOnce({ job: job() });
    const first = files.download(false);
    expect(files.starting).toBe(true);
    expect(await files.download(false)).toBe(false);
    await first;
    expect(deps.download).toHaveBeenCalledOnce();
    expect(files.starting).toBe(false);
    stop();
  });

  it('is not undone by an older answer still on its way', async () => {
    let late: (value: CourseFilesResponse) => void = () => {};
    deps.load.mockResolvedValueOnce(answer({ busy_with: OTHER }));
    const files = new CourseFiles(KEY, deps);
    const stop = files.start();
    await flush();
    deps.load.mockReturnValueOnce(new Promise((resolve) => (late = resolve)));
    void files.refresh();
    deps.download.mockResolvedValueOnce({ job: job({ id: 9 }) });
    await files.download(false);
    late(answer({ busy_with: OTHER }));
    await flush();
    expect(files.resource.data?.job?.id).toBe(9);
    expect(files.resource.data?.busy_with).toBeNull();
    stop();
  });
});

describe('stop', () => {
  it('asks to stop, says it stops after the current file, then sees it stopped', async () => {
    const files = setup(answer({ job: job() }));
    const stop = files.start();
    await flush();
    deps.stop.mockResolvedValueOnce(undefined);
    deps.load
      .mockResolvedValueOnce(answer({ job: job({ opened: 2 }) }))
      .mockResolvedValue(answer({ job: job({ state: 'stopped', opened: 2 }) }));
    await files.stop();
    expect(deps.stop).toHaveBeenCalledOnce();
    expect(files.stopSentFor).toBe(7);
    await vi.advanceTimersByTimeAsync(RUNNING_POLL_MS);
    expect(files.resource.data?.job?.state).toBe('stopped');
    expect(files.stopSentFor).toBeNull();
    expect(files.announcement).toContain('Download stopped.');
    await vi.advanceTimersByTimeAsync(60_000);
    expect(deps.load).toHaveBeenCalledTimes(4);
    stop();
  });

  it('reports a stop that did not get through', async () => {
    const files = setup(answer({ job: job() }));
    const stop = files.start();
    await flush();
    deps.stop.mockRejectedValueOnce(new ApiError('the database is locked', 500));
    deps.load.mockResolvedValue(answer({ job: job() }));
    await files.stop();
    expect(files.stopError).toMatchObject({
      title: 'Not stopped.',
      message: 'the database is locked',
    });
    expect(files.stopSentFor).toBeNull();
    stop();
  });
});
