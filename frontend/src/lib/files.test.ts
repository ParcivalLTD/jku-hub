import { describe, expect, it } from 'vitest';
import type { CourseFilesResponse, DownloadedFile, DownloadJob, MoodleFiles } from './api/types';
import {
  BUSY_POLL_MS,
  busyElsewhere,
  canDownload,
  collapse,
  downloadFailure,
  fileCounts,
  filesSummary,
  formatSize,
  isRunning,
  jobAnnouncement,
  jobCounts,
  jobEnded,
  jobSummary,
  jobTitle,
  localPath,
  pollDelay,
  RETRY_POLL_MS,
  RUNNING_POLL_MS,
  stopFailure,
  visibleText,
} from './files';

const KEY = '2030W-999.001';
const OTHER = '2030W-999.002';

const file = (path: string, on_disk = true): DownloadedFile => ({
  path,
  activity: 'Folien',
  size: 1000,
  downloaded_at: '2030-11-27T10:00:00+01:00',
  on_disk,
});

const course = (files: DownloadedFile[] = []): MoodleFiles => ({
  moodle_course_id: 1,
  name: 'Erfundene Algorithmen',
  folder: 'C:\\Users\\Mock\\Uni\\2030W\\Erfundene Algorithmen',
  files,
});

const job = (fields: Partial<DownloadJob> = {}): DownloadJob => ({
  id: 1,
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
  courses: [course()],
  job: null,
  busy_with: null,
  ...fields,
});

describe('formatSize', () => {
  it.each([
    [0, '0 kB'],
    [1, '1 kB'],
    [499, '1 kB'],
    [1_500, '2 kB'],
    [245_000, '245 kB'],
    [999_499, '999 kB'],
    [999_500, '1.0 MB'],
    [3_400_000, '3.4 MB'],
    [9_940_000, '9.9 MB'],
    [12_500_000, '13 MB'],
    [120_000_000, '120 MB'],
    [999_499_999, '999 MB'],
    [2_500_000_000, '2.5 GB'],
  ])('%s bytes are %s', (bytes, text) => {
    expect(formatSize(bytes)).toBe(text);
  });

  it.each([-1, Number.NaN, Number.POSITIVE_INFINITY])('says so for a size of %s', (bytes) => {
    expect(formatSize(bytes)).toBe('Size unknown');
  });
});

describe('visibleText', () => {
  it('leaves ordinary text, Unicode and HTML as they are', () => {
    for (const text of [
      'Übungen/Lösung – Öl & Süßes.pdf',
      '数学讲义 第1章.pdf',
      'مرحبا بالعالم.txt',
      '📚 Literatur.txt',
      '<img src=x onerror=alert(1)>',
      'Familie 👨‍👩‍👧.txt',
    ]) {
      expect(visibleText(text)).toBe(text);
    }
  });

  it('shows the bidi override that would make "exe" look like "pdf"', () => {
    expect(visibleText('Rechnung\u202efdp.exe')).toBe('Rechnung[U+202E]fdp.exe');
  });

  it('shows control characters, isolates and separators', () => {
    expect(visibleText('a\nb\tc\u0000d\u007fe\u0085f')).toBe(
      'a[U+000A]b[U+0009]c[U+0000]d[U+007F]e[U+0085]f',
    );
    expect(visibleText('\u2066x\u2069\u200e\u200f\u061c\u2028\u2029')).toBe(
      '[U+2066]x[U+2069][U+200E][U+200F][U+061C][U+2028][U+2029]',
    );
  });
});

describe('localPath', () => {
  it('writes the path the way a Windows folder does', () => {
    expect(localPath('Übungen/Blatt 1.pdf', 'C:\\Users\\Mock\\Uni')).toBe('Übungen\\Blatt 1.pdf');
    expect(localPath('a/b/c.pdf', '\\\\server\\share\\Uni')).toBe('a\\b\\c.pdf');
  });

  it('keeps "/" below any other folder', () => {
    expect(localPath('Übungen/Blatt 1.pdf', '/home/mock/Uni')).toBe('Übungen/Blatt 1.pdf');
    expect(localPath('a/b.pdf', 'Uni\\relative')).toBe('a/b.pdf');
  });
});

describe('file counts', () => {
  it('counts the files and those no longer on disk', () => {
    const c = course([file('a.pdf'), file('b.pdf', false), file('c.pdf')]);
    expect(fileCounts(c)).toEqual({ total: 3, missing: 1 });
    expect(filesSummary(c)).toBe('3 files downloaded, 1 no longer on this computer');
  });

  it('says when nothing was downloaded, and counts one file as one', () => {
    expect(filesSummary(course())).toBe('No files downloaded yet');
    expect(filesSummary(course([file('a.pdf')]))).toBe('1 file downloaded');
  });
});

describe('collapse', () => {
  const items = Array.from({ length: 40 }, (_, i) => i);

  it('shows the first ones of a long list and counts the rest', () => {
    const { shown, hidden } = collapse(items, 10, false);
    expect(shown).toEqual(items.slice(0, 10));
    expect(hidden).toBe(30);
  });

  it('shows everything when expanded or short', () => {
    expect(collapse(items, 10, true)).toEqual({ shown: items, hidden: 0 });
    expect(collapse(items.slice(0, 10), 10, false)).toEqual({
      shown: items.slice(0, 10),
      hidden: 0,
    });
    expect(collapse(items.slice(0, 6), 5, false).hidden).toBe(1);
  });
});

describe('whether a download can start', () => {
  it('can when the course has a Moodle course and nothing runs', () => {
    expect(canDownload(answer(), KEY)).toBe(true);
    expect(canDownload(answer({ job: job({ state: 'done' }) }), KEY)).toBe(true);
  });

  it('cannot without a Moodle course, without data, or while this course downloads', () => {
    expect(canDownload(answer({ courses: [] }), KEY)).toBe(false);
    expect(canDownload(null, KEY)).toBe(false);
    expect(canDownload(answer({ job: job() }), KEY)).toBe(false);
  });

  it('cannot while another course downloads', () => {
    const data = answer({ busy_with: OTHER });
    expect(busyElsewhere(data, KEY)).toBe(true);
    expect(canDownload(data, KEY)).toBe(false);
  });

  it('does not count its own course as another one', () => {
    expect(busyElsewhere(answer({ busy_with: KEY }), KEY)).toBe(false);
    expect(busyElsewhere(null, KEY)).toBe(false);
  });
});

describe('pollDelay', () => {
  it('polls every 2 s while this course downloads', () => {
    expect(RUNNING_POLL_MS).toBe(2000);
    expect(pollDelay(answer({ job: job() }), KEY, false)).toBe(2000);
  });

  it('polls now and then while another course downloads', () => {
    expect(pollDelay(answer({ busy_with: OTHER }), KEY, false)).toBe(BUSY_POLL_MS);
  });

  it.each(['done', 'stopped', 'failed'] as const)('does not poll once the job is %s', (state) => {
    expect(pollDelay(answer({ job: job({ state }) }), KEY, false)).toBeNull();
  });

  it('does not poll without a job, or without data', () => {
    expect(pollDelay(answer(), KEY, false)).toBeNull();
    expect(pollDelay(null, KEY, false)).toBeNull();
    expect(pollDelay(answer({ busy_with: KEY }), KEY, false)).toBeNull();
  });

  it('waits longer after a failed request, and still not at all when nothing runs', () => {
    expect(pollDelay(answer({ job: job() }), KEY, true)).toBe(RETRY_POLL_MS);
    expect(pollDelay(answer(), KEY, true)).toBeNull();
  });
});

describe('jobEnded', () => {
  it('sees a running job end', () => {
    expect(jobEnded(job(), job({ state: 'done' }))).toBe(true);
    expect(jobEnded(job(), job({ state: 'failed' }))).toBe(true);
    expect(jobEnded(job(), null)).toBe(true);
    expect(jobEnded(job({ id: 1 }), job({ id: 2 }))).toBe(true);
  });

  it('sees nothing end while it runs, or when it was over already', () => {
    expect(jobEnded(job(), job({ opened: 3 }))).toBe(false);
    expect(jobEnded(null, job({ state: 'done' }))).toBe(false);
    expect(jobEnded(undefined, null)).toBe(false);
    expect(jobEnded(job({ state: 'done' }), job({ state: 'done' }))).toBe(false);
  });

  it('knows a running job', () => {
    expect(isRunning(job())).toBe(true);
    expect(isRunning(job({ state: 'stopped' }))).toBe(false);
    expect(isRunning(null)).toBe(false);
  });
});

describe('job texts', () => {
  it('names each state', () => {
    expect(jobTitle(job())).toBe('Downloading from Moodle…');
    expect(jobTitle(job({ state: 'done' }))).toBe('Download finished');
    expect(jobTitle(job({ state: 'stopped' }))).toBe('Download stopped');
    expect(jobTitle(job({ state: 'failed' }))).toBe('Download failed');
  });

  it('counts pages opened, files downloaded and unchanged ones', () => {
    const j = job({ opened: 12, downloaded: 3, unchanged: 5 });
    expect(jobCounts(j)).toEqual([
      { label: 'Opened', value: 12 },
      { label: 'Downloaded', value: 3 },
      { label: 'Unchanged', value: 5 },
    ]);
    expect(jobSummary(j)).toBe('Opened 12 pages in Moodle, downloaded 3 files, 5 unchanged.');
    expect(jobSummary(job({ opened: 1, downloaded: 1 }))).toBe(
      'Opened 1 page in Moodle, downloaded 1 file, 0 unchanged.',
    );
  });

  it('says when nothing was opened', () => {
    expect(jobSummary(job())).toBe('Nothing opened in Moodle yet.');
    expect(jobSummary(job({ state: 'failed' }))).toBe('Nothing was opened in Moodle.');
  });

  it('announces the start and the end with the reason', () => {
    expect(jobAnnouncement(job())).toBe('Download started.');
    expect(jobAnnouncement(job({ state: 'failed', error: 'JKU login needed' }))).toBe(
      'Download failed. JKU login needed. Nothing was opened in Moodle.',
    );
    expect(jobAnnouncement(job({ state: 'done', opened: 2, downloaded: 2 }))).toBe(
      'Download finished. Opened 2 pages in Moodle, downloaded 2 files, 0 unchanged.',
    );
  });
});

describe('failures', () => {
  it.each([
    [409, 'Only one download runs at a time'],
    [404, 'knows no Moodle course'],
    [400, 'did not get the confirmation'],
  ])('explains a %s of the download', (status, note) => {
    const failure = downloadFailure(status);
    expect(failure.title).toBe('Not started.');
    expect(failure.note).toContain(note);
  });

  it('claims nothing it cannot know about other failures', () => {
    expect(downloadFailure(500)).toEqual({ title: 'Not started.', note: '' });
    expect(downloadFailure(0)).toEqual({ title: 'Not started.', note: '' });
    expect(downloadFailure(null).note).toBe('');
  });

  it('explains a failed stop', () => {
    expect(stopFailure(409).title).toBe('Nothing to stop.');
    expect(stopFailure(500)).toEqual({ title: 'Not stopped.', note: 'The download goes on.' });
  });
});
