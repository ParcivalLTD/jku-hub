import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { SAVED_AT_HEADER } from '../offline';
import {
  api,
  ApiError,
  isSilent,
  OFFLINE_ACTION,
  request,
  savedAt,
  setAnswerHandler,
  setServerDateHandler,
  setUnauthorizedHandler,
} from './client';

const unauthorized = vi.fn();
const serverDate = vi.fn();
const fetchMock = vi.fn<(input: string, init: RequestInit) => Promise<Response>>();

function answer(status: number, body?: unknown, headers: Record<string, string> = {}): void {
  const text = body === undefined ? null : typeof body === 'string' ? body : JSON.stringify(body);
  fetchMock.mockResolvedValueOnce(new Response(text, { status, headers }));
}

function sent(): { path: string; init: RequestInit; headers: Record<string, string> } {
  const [path, init] = fetchMock.mock.calls[0] ?? ['', {}];
  return { path, init, headers: init.headers as Record<string, string> };
}

beforeEach(() => {
  vi.stubGlobal('fetch', fetchMock);
  vi.spyOn(console, 'warn').mockImplementation(() => {});
  setUnauthorizedHandler(unauthorized);
  setServerDateHandler(serverDate);
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  fetchMock.mockReset();
  unauthorized.mockReset();
  serverDate.mockReset();
});

describe('state-changing requests', () => {
  it.each([
    ['visit', () => api.visit()],
    ['logout', () => api.logout()],
    ['relogin', () => api.relogin()],
  ])('%s sends a JSON content type and an empty object', async (_name, call) => {
    answer(204);
    await call();
    expect(sent().init.method).toBe('POST');
    expect(sent().headers['Content-Type']).toBe('application/json');
    expect(sent().init.body).toBe('{}');
  });

  it('syncs everything with {} and one source by name', async () => {
    answer(202, { started: ['a', 'b'] });
    expect(await api.sync()).toEqual({ started: ['a', 'b'] });
    expect(sent().init.body).toBe('{}');
    fetchMock.mockClear();
    answer(202, { started: ['a'] });
    await api.sync('a');
    expect(sent().init.body).toBe('{"connector":"a"}');
  });

  it('patches only the given fields', async () => {
    answer(200, { id: 7, done: true, hidden: false });
    await api.patchDeadline(7, { done: true });
    expect(sent().path).toBe('/api/deadlines/7');
    expect(sent().init.method).toBe('PATCH');
    expect(sent().headers['Content-Type']).toBe('application/json');
    expect(sent().init.body).toBe('{"done":true}');
  });
});

describe('queries', () => {
  it('asks for a week by its start', async () => {
    answer(200, { week_start: '2026-11-30', days: [], changes: [] });
    await api.week('2026-11-30');
    expect(sent().path).toBe('/api/week?start=2026-11-30');
    expect(sent().init.body).toBeUndefined();
  });

  it('asks for done and hidden deadlines explicitly', async () => {
    answer(200, []);
    await api.deadlines(true, false);
    expect(sent().path).toBe('/api/deadlines?include_done=true&include_hidden=false');
  });

  it('passes on the server date', async () => {
    answer(200, [], { Date: 'Sun, 29 Nov 2026 10:00:00 GMT' });
    await api.connectors();
    expect(serverDate).toHaveBeenCalledWith('Sun, 29 Nov 2026 10:00:00 GMT');
  });
});

describe('failures', () => {
  it('reports 401 to the handler and stays silent itself', async () => {
    answer(401, { detail: 'not authenticated' });
    const error: unknown = await api.connectors().catch((e: unknown) => e);
    expect(unauthorized).toHaveBeenCalledOnce();
    expect(isSilent(error)).toBe(true);
  });

  it('does not treat a wrong password as a lost session', async () => {
    answer(401, { detail: 'wrong password' });
    await expect(api.login('x')).rejects.toMatchObject({ status: 401, message: 'wrong password' });
    expect(unauthorized).not.toHaveBeenCalled();
  });

  it('shows the detail of the answer', async () => {
    answer(429, { detail: 'too many attempts' });
    await expect(api.login('x')).rejects.toMatchObject({
      status: 429,
      message: 'too many attempts',
    });
  });

  it.each([
    [500, '<h1>Traceback</h1>', 'JKU Hub had an internal error (500).'],
    [502, '', 'Cannot reach JKU Hub (502). Is it running?'],
    [404, '', 'JKU Hub does not know this item (404).'],
    [422, { detail: [{ loc: ['body'] }] }, 'JKU Hub rejected the request (422).'],
  ])('never shows the raw body of a %s', async (status, body, message) => {
    answer(status, body);
    await expect(request('/api/x')).rejects.toMatchObject({ message, status });
  });

  it('explains an unreachable backend', async () => {
    fetchMock.mockRejectedValueOnce(new TypeError('Failed to fetch'));
    await expect(request('/api/x')).rejects.toMatchObject({
      message: 'Cannot reach JKU Hub. Is the backend running?',
      status: 0,
    });
  });

  it.each([['<!doctype html>'], [{ something: 'else' }], [[]]])(
    'refuses an answer of the wrong shape: %j',
    async (body) => {
      answer(200, body);
      await expect(api.today()).rejects.toBeInstanceOf(ApiError);
    },
  );

  it('treats a superseded request as silent', async () => {
    const controller = new AbortController();
    fetchMock.mockImplementationOnce(() => {
      controller.abort();
      return Promise.reject(new DOMException('aborted', 'AbortError'));
    });
    const error: unknown = await api.connectors(controller.signal).catch((e: unknown) => e);
    expect(isSilent(error)).toBe(true);
  });
});

describe('milestone 2 endpoints', () => {
  const average = { value: null, ects: 0, count: 0 };

  it.each([
    ['/api/grades', { grades: [], average, average_by_term: [] }, () => api.grades()],
    ['/api/progress', { ects_done: 0, modules: [], unmatched: [] }, () => api.progress()],
    ['/api/exams?past=false', { exams: [], term_dates: [] }, () => api.exams(false)],
    ['/api/exams?past=true', { exams: [], term_dates: [] }, () => api.exams(true)],
    ['/api/courses', { terms: [], term: null, courses: [] }, () => api.courses(null)],
    ['/api/courses?term=2030W', { terms: [], courses: [] }, () => api.courses('2030W')],
    ['/api/news?limit=50', { changes: [], next_before: null }, () => api.news(null)],
    ['/api/news?before=7&limit=50', { changes: [], next_before: null }, () => api.news(7)],
    ['/api/search?q=algo', [], () => api.search('algo')],
  ])('%s', async (path, body, call) => {
    answer(200, body);
    expect(await call()).toEqual(body);
    expect(sent().path).toBe(path);
    expect(sent().init.method).toBe('GET');
  });

  it('encodes what the user typed and what comes from the address bar', async () => {
    answer(200, []);
    await api.search('a&b=c #ü/..');
    expect(sent().path).toBe('/api/search?q=a%26b%3Dc%20%23%C3%BC%2F..');
    fetchMock.mockClear();
    answer(404, { detail: 'no such course' });
    await expect(api.course('../login?x')).rejects.toMatchObject({ status: 404 });
    expect(sent().path).toBe('/api/courses/..%2Flogin%3Fx');
    fetchMock.mockClear();
    answer(200, { terms: [], courses: [] });
    await api.courses('2030W&x');
    expect(sent().path).toBe('/api/courses?term=2030W%26x');
  });

  it.each([
    ['grades', () => api.grades()],
    ['progress', () => api.progress()],
    ['exams', () => api.exams(false)],
    ['courses', () => api.courses(null)],
    ['course', () => api.course('2030W-1')],
    ['news', () => api.news(null)],
    ['search', () => api.search('algo')],
  ])('%s refuses an answer of the wrong shape', async (_name, call) => {
    answer(200, { something: 'else' });
    await expect(call()).rejects.toBeInstanceOf(ApiError);
  });
});

describe('milestone 3 endpoints', () => {
  it.each([
    ['/api/mensa', { restaurants: [], as_of: null }, () => api.mensa()],
    ['/api/rooms', { halls: [], buildings: [] }, () => api.rooms()],
    [
      '/api/planner',
      { current_term: '2030W', terms: [], modules: [], by_term: [] },
      () => api.planner(),
    ],
    [
      '/api/planner/courses/12',
      { page_id: 12, title: 'x', url: 'u', fields: [], prerequisites: null },
      () => api.courseInfo(12),
    ],
    [
      '/api/timer',
      { running: null, today_minutes: 0, week: [], by_course: [], sessions: [] },
      () => api.timer(),
    ],
  ])('GET %s', async (path, body, call) => {
    answer(200, body);
    expect(await call()).toEqual(body);
    expect(sent().path).toBe(path);
    expect(sent().init.method).toBe('GET');
  });

  it('looks up a room, which may be unknown', async () => {
    answer(200, null);
    expect(await api.lookupRoom('S3 048&x')).toBeNull();
    expect(sent().path).toBe('/api/rooms/lookup?q=S3%20048%26x');
    fetchMock.mockClear();
    answer(200, { raw: 'S3 048', code: 'S3 048', building_name: 'S3' });
    expect(await api.lookupRoom('S3 048')).toMatchObject({ code: 'S3 048' });
    answer(200, { something: 'else' });
    await expect(api.lookupRoom('x')).rejects.toBeInstanceOf(ApiError);
  });

  const session = { id: 1, started_at: 'x', ended_at: null, minutes: 0 };

  it.each([
    [
      'POST',
      '/api/planner/items',
      '{"term":"2031S","title":"Netze","course_type":null}',
      () => api.plan({ term: '2031S', title: 'Netze', course_type: null }),
      201,
      { id: 3 },
    ],
    [
      'PATCH',
      '/api/planner/items/3',
      '{"term":"2031W"}',
      () => api.movePlan(3, '2031W'),
      204,
      undefined,
    ],
    ['DELETE', '/api/planner/items/3', '{}', () => api.removePlan(3), 204, undefined],
    [
      'POST',
      '/api/timer/start',
      '{"course_key":"2030W-1"}',
      () => api.startTimer({ course_key: '2030W-1' }),
      201,
      session,
    ],
    ['POST', '/api/timer/start', '{}', () => api.startTimer({}), 201, session],
    ['POST', '/api/timer/stop', '{}', () => api.stopTimer(), 200, session],
    ['DELETE', '/api/timer/sessions/1', '{}', () => api.deleteSession(1), 204, undefined],
  ])('%s %s sends JSON', async (method, path, body, call, status, reply) => {
    answer(status, reply);
    await call();
    expect(sent().path).toBe(path);
    expect(sent().init.method).toBe(method);
    expect(sent().headers['Content-Type']).toBe('application/json');
    expect(sent().init.body).toBe(body);
  });

  it.each([
    ['mensa', () => api.mensa()],
    ['rooms', () => api.rooms()],
    ['planner', () => api.planner()],
    ['course info', () => api.courseInfo(1)],
    ['timer', () => api.timer()],
    ['start', () => api.startTimer({})],
  ])('%s refuses an answer of the wrong shape', async (_name, call) => {
    answer(200, { something: 'else' });
    await expect(call()).rejects.toBeInstanceOf(ApiError);
  });
});

describe('milestone 3, part 2 endpoints', () => {
  const settings = {
    feed: { enabled: false, path: null },
    notifications: {
      configured: false,
      target: null,
      details: false,
      last_sent_at: null,
      last_error: null,
      refused: null,
    },
    moodle_content: false,
  };

  it('reads the settings', async () => {
    answer(200, settings);
    expect(await api.settings()).toEqual(settings);
    expect(sent().path).toBe('/api/settings');
    expect(sent().init.method).toBe('GET');
  });

  it.each([
    [{ something: 'else' }],
    [{ ...settings, feed: null }],
    [{ ...settings, notifications: {} }],
  ])('refuses settings of the wrong shape: %j', async (body) => {
    answer(200, body);
    await expect(api.settings()).rejects.toBeInstanceOf(ApiError);
  });

  it.each([
    ['/api/feed/rotate', '{}', () => api.rotateFeed(), 200, { path: '/feed/abc.ics' }],
    ['/api/feed/disable', '{}', () => api.disableFeed(), 204, undefined],
    ['/api/notifications/test', '{}', () => api.testNotification(), 204, undefined],
  ])('POST %s sends JSON', async (path, body, call, status, reply) => {
    answer(status, reply);
    expect(await call()).toEqual(reply);
    expect(sent().path).toBe(path);
    expect(sent().init.method).toBe('POST');
    expect(sent().headers['Content-Type']).toBe('application/json');
    expect(sent().init.body).toBe(body);
  });

  it.each([
    ['rotate', () => api.rotateFeed(), { path: null }],
    ['rotate', () => api.rotateFeed(), {}],
  ])('%s refuses an answer of the wrong shape: %j', async (_name, call, body) => {
    answer(200, body);
    await expect(call()).rejects.toBeInstanceOf(ApiError);
  });

  it('reports what the ntfy server said', async () => {
    answer(502, { detail: 'ntfy answered 403 forbidden' });
    await expect(api.testNotification()).rejects.toMatchObject({
      status: 502,
      message: 'ntfy answered 403 forbidden',
    });
  });
});

describe('Moodle file downloads', () => {
  const files = {
    courses: [{ moodle_course_id: 1, name: 'Algo', folder: 'C:\\Uni\\Algo', files: [] }],
    job: null,
    busy_with: null,
  };
  const job = { id: 4, course_key: '2030W-999.001', state: 'running' };

  it('asks for a course’s files with its key escaped', async () => {
    answer(200, files);
    expect(await api.courseFiles('2030W-999.001')).toEqual(files);
    expect(sent().path).toBe('/api/courses/2030W-999.001/files');
    expect(sent().init.method).toBe('GET');
    fetchMock.mockClear();
    answer(200, files);
    await api.courseFiles('a/b?c');
    expect(sent().path).toBe('/api/courses/a%2Fb%3Fc/files');
  });

  it.each([
    { courses: null, job: null, busy_with: null },
    { courses: [{ name: 'x' }], job: null, busy_with: null },
    { courses: [{ name: 'x', folder: 'y', files: 'z' }], job: null, busy_with: null },
    { courses: [] },
  ])('rejects an answer it does not understand: %j', async (body) => {
    answer(200, body);
    await expect(api.courseFiles('k')).rejects.toMatchObject({ status: 0 });
  });

  it('starts a download only with the confirmation, and says whether to open old files again', async () => {
    answer(202, { job });
    expect(await api.downloadFiles('2030W-999.001', false)).toEqual({ job });
    expect(sent().path).toBe('/api/courses/2030W-999.001/files');
    expect(sent().init.method).toBe('POST');
    expect(sent().headers['Content-Type']).toBe('application/json');
    expect(JSON.parse(sent().init.body as string)).toEqual({ confirm: true, again: false });
    fetchMock.mockClear();
    answer(202, { job });
    await api.downloadFiles('2030W-999.001', true);
    expect(JSON.parse(sent().init.body as string)).toEqual({ confirm: true, again: true });
  });

  it.each([
    [409, 'a download is already running'],
    [404, 'no Moodle course for this course'],
    [400, 'confirm must be true'],
  ])('reports a %s of the download with its status', async (status, detail) => {
    answer(status, { detail });
    await expect(api.downloadFiles('k', false)).rejects.toMatchObject({ status, message: detail });
  });

  it('stops the running download with an empty object', async () => {
    answer(204);
    await api.stopDownload();
    expect(sent().path).toBe('/api/files/stop');
    expect(sent().init.method).toBe('POST');
    expect(sent().init.body).toBe('{}');
  });

  it('says that a download asked for offline is not queued', async () => {
    fetchMock.mockRejectedValueOnce(new TypeError('Failed to fetch'));
    await expect(api.downloadFiles('k', false)).rejects.toMatchObject({
      message: OFFLINE_ACTION,
      status: 0,
    });
    expect(fetchMock).toHaveBeenCalledOnce();
  });
});

describe('offline copies', () => {
  const answers = vi.fn();

  beforeEach(() => setAnswerHandler(answers));
  afterEach(() => answers.mockReset());

  it('marks an answer from the offline copy and keeps its old date from the clock', async () => {
    answer(
      200,
      { restaurants: [], as_of: null },
      // A kept answer has no Date header; should one slip through, it must not set the clock.
      { [SAVED_AT_HEADER]: '2030-11-26T08:00:00Z', Date: 'Tue, 26 Nov 2030 08:00:00 GMT' },
    );
    const menu = await api.mensa();
    expect(savedAt(menu)).toBe('2030-11-26T08:00:00Z');
    expect(serverDate).not.toHaveBeenCalled();
    expect(answers).toHaveBeenCalledWith({
      method: 'GET',
      path: '/api/mensa',
      savedAt: '2030-11-26T08:00:00Z',
    });
  });

  it('marks nothing for an answer from the network', async () => {
    answer(200, { restaurants: [], as_of: null }, { Date: 'Sun, 29 Nov 2026 10:00:00 GMT' });
    const menu = await api.mensa();
    expect(savedAt(menu)).toBeNull();
    expect(serverDate).toHaveBeenCalledOnce();
    expect(answers).toHaveBeenCalledWith({ method: 'GET', path: '/api/mensa', savedAt: null });
  });

  it('says that a change made offline is not queued', async () => {
    fetchMock.mockRejectedValueOnce(new TypeError('Failed to fetch'));
    await expect(api.stopTimer()).rejects.toMatchObject({ message: OFFLINE_ACTION, status: 0 });
    expect(OFFLINE_ACTION).toContain('Nothing is queued or sent later');
    expect(answers).not.toHaveBeenCalled();
  });
});

describe('chat', () => {
  const status = {
    enabled: true,
    model: 'claude',
    setup: null,
    usage_month: {
      answers: 1,
      input_tokens: 2,
      output_tokens: 3,
      cache_read_tokens: 4,
      cache_write_tokens: 5,
    },
  };
  const user = { role: 'user', text: 'Hi', at: '2030-11-27T10:00:00+01:00' };
  const assistant = { role: 'assistant', text: 'Hello', tools: [], notice: null, at: user.at };

  it('reads the status, the threads and one thread', async () => {
    answer(200, status);
    expect(await api.chatStatus()).toEqual(status);
    expect(sent().path).toBe('/api/chat');
    fetchMock.mockClear();
    answer(200, [{ id: 7, title: 'Lunch', updated_at: user.at }]);
    await api.chatThreads();
    expect(sent().path).toBe('/api/chat/threads');
    fetchMock.mockClear();
    answer(200, { id: 7, title: 'Lunch', turns: [user, assistant] });
    expect((await api.chatThread(7)).turns).toHaveLength(2);
    expect(sent().path).toBe('/api/chat/threads/7');
  });

  it.each([
    ['a status without usage', () => api.chatStatus(), { ...status, usage_month: {} }],
    ['a thread list entry without a title', () => api.chatThreads(), [{ id: 7, updated_at: '' }]],
    [
      'an assistant turn without tools',
      () => api.chatThread(7),
      { id: 7, title: 'x', turns: [{ ...assistant, tools: undefined }] },
    ],
    [
      'a turn of an unknown role',
      () => api.chatThread(7),
      { id: 7, title: 'x', turns: [{ ...user, role: 'system' }] },
    ],
  ])('refuses %s', async (_name, call, body) => {
    answer(200, body);
    await expect(call()).rejects.toBeInstanceOf(ApiError);
  });

  it('deletes a thread', async () => {
    answer(204);
    await api.deleteChatThread(7);
    expect(sent().path).toBe('/api/chat/threads/7');
    expect(sent().init.method).toBe('DELETE');
  });

  describe('asking', () => {
    const encoder = new TextEncoder();

    /** A streamed answer whose chunks arrive when pushed, and which fails once `signal` aborts. */
    function stream(signal: AbortSignal) {
      let control!: ReadableStreamDefaultController<Uint8Array>;
      const body = new ReadableStream<Uint8Array>({
        start(c) {
          control = c;
        },
      });
      signal.addEventListener('abort', () =>
        control.error(new DOMException('aborted', 'AbortError')),
      );
      return {
        body,
        push: (text: string) => control.enqueue(encoder.encode(text)),
        end: () => control.close(),
      };
    }

    async function collect(events: AsyncIterable<unknown>): Promise<unknown[]> {
      const seen: unknown[] = [];
      for await (const event of events) seen.push(event);
      return seen;
    }

    it('sends the question as JSON and streams the events', async () => {
      fetchMock.mockImplementationOnce((_path, init) => {
        const s = stream(init.signal as AbortSignal);
        s.push('{"type":"thread","id":7,"title":"Lunch"}\n{"type":"text","text":"Pa');
        s.push('sta"}\n{"type":"done"}\n');
        s.end();
        return Promise.resolve(new Response(s.body, { status: 200 }));
      });
      const events = await api.askChat(
        { thread_id: null, question: 'Lunch?' },
        new AbortController().signal,
      );
      expect(await collect(events)).toEqual([
        { type: 'thread', id: 7, title: 'Lunch' },
        { type: 'text', text: 'Pasta' },
        { type: 'done' },
      ]);
      expect(sent().path).toBe('/api/chat/ask');
      expect(sent().init).toMatchObject({ method: 'POST', credentials: 'same-origin' });
      expect(sent().headers['Content-Type']).toBe('application/json');
      expect(sent().init.body).toBe('{"thread_id":null,"question":"Lunch?"}');
    });

    it('waits for the answer to begin only so long, but not for its end', async () => {
      vi.useFakeTimers();
      try {
        let push!: (text: string) => void;
        let end!: () => void;
        fetchMock.mockImplementationOnce((_path, init) => {
          const s = stream(init.signal as AbortSignal);
          push = s.push;
          end = s.end;
          return Promise.resolve(new Response(s.body, { status: 200 }));
        });
        const events = collect(await api.askChat({ question: 'x' }, new AbortController().signal));
        await vi.advanceTimersByTimeAsync(10 * 60_000);
        push('{"type":"done"}\n');
        end();
        expect(await events).toEqual([{ type: 'done' }]);

        fetchMock.mockImplementationOnce(
          (_path, init) =>
            new Promise((_resolve, reject) => {
              (init.signal as AbortSignal).addEventListener('abort', () =>
                reject(new DOMException('timeout', 'AbortError')),
              );
            }),
        );
        const late = api.askChat({ question: 'x' }, new AbortController().signal);
        const failure = expect(late).rejects.toMatchObject({
          message: 'JKU Hub did not answer in time.',
          status: 0,
        });
        await vi.advanceTimersByTimeAsync(20_000);
        await failure;
      } finally {
        vi.useRealTimers();
      }
    });

    it('simply ends, without an error, once stopped', async () => {
      const controller = new AbortController();
      fetchMock.mockImplementationOnce((_path, init) => {
        const s = stream(init.signal as AbortSignal);
        s.push('{"type":"thread","id":7,"title":"Lunch"}\n');
        return Promise.resolve(new Response(s.body, { status: 200 }));
      });
      const seen: unknown[] = [];
      for await (const event of await api.askChat({ question: 'x' }, controller.signal)) {
        seen.push(event);
        controller.abort();
      }
      expect(seen).toEqual([{ type: 'thread', id: 7, title: 'Lunch' }]);
    });

    it('rejects with what JKU Hub said when no answer begins', async () => {
      answer(409, { detail: 'Claude is busy with another answer.' });
      await expect(
        api.askChat({ question: 'x' }, new AbortController().signal),
      ).rejects.toMatchObject({ message: 'Claude is busy with another answer.', status: 409 });
      answer(401, { detail: 'not authenticated' });
      await expect(
        api.askChat({ question: 'x' }, new AbortController().signal),
      ).rejects.toMatchObject({ status: 401 });
      expect(unauthorized).toHaveBeenCalledOnce();
    });

    it('says that a question asked offline is not queued', async () => {
      fetchMock.mockRejectedValueOnce(new TypeError('Failed to fetch'));
      await expect(
        api.askChat({ question: 'x' }, new AbortController().signal),
      ).rejects.toMatchObject({ message: OFFLINE_ACTION, status: 0 });
    });
  });
});
