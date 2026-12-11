import { parseNdjson } from '../chat/ndjson';
import { SAVED_AT_HEADER } from '../offline';
import type {
  AskBody,
  ChatEvent,
  ChatStatus,
  ChatThread,
  ChatThreadInfo,
  Connector,
  CourseDetail,
  CourseFilesResponse,
  CourseInfo,
  CoursesResponse,
  Deadline,
  DeadlinePatch,
  DownloadJob,
  ExamsResponse,
  GradesResponse,
  MensaResponse,
  NewsResponse,
  PlanItemBody,
  Planner,
  Progress,
  Room,
  RoomsResponse,
  SearchHit,
  SessionInfo,
  Settings,
  StartBody,
  StudySession,
  SyncResponse,
  Timer,
  TodayResponse,
  WeekResponse,
} from './types';

const TIMEOUT_MS = 20_000;
const NEWS_PAGE = 50;
const BAD_ANSWER = 'JKU Hub sent an answer this page does not understand.';
/** Nothing is queued while offline, so a change that did not get through is simply not made. */
export const OFFLINE_ACTION =
  'Offline: JKU Hub cannot be reached. Nothing is queued or sent later, so try again once it is back.';

/** An API failure with a message that can be shown to the user as is. */
export class ApiError extends Error {
  /** HTTP status, or 0 when no usable answer arrived. */
  readonly status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

export type FetchLike = (input: string, init: RequestInit) => Promise<Response>;

let onUnauthorized: () => void = () => {};

/** Called whenever a request other than the login itself answers 401. */
export function setUnauthorizedHandler(handler: () => void): void {
  onUnauthorized = handler;
}

let onServerDate: (date: string) => void = () => {};

/** Called with the Date header of every answer from the network (not of a kept one). */
export function setServerDateHandler(handler: (date: string) => void): void {
  onServerDate = handler;
}

export interface AnswerInfo {
  method: string;
  path: string;
  /** When the service worker kept this answer (ISO), or null for an answer from the network. */
  savedAt: string | null;
}

let onAnswer: (info: AnswerInfo) => void = () => {};

/** Called for every answer that arrived, from the network or from the offline copy. */
export function setAnswerHandler(handler: (info: AnswerInfo) => void): void {
  onAnswer = handler;
}

// Answers that came from the offline copy, with the moment they were kept.
const savedAnswers = new WeakMap<object, string>();

/** When the service worker kept this answer (ISO), or null when it came from the network. */
export function savedAt(answer: unknown): string | null {
  return typeof answer === 'object' && answer !== null ? (savedAnswers.get(answer) ?? null) : null;
}

export function errorMessage(error: unknown): string {
  if (error instanceof Error && error.message) return error.message;
  return 'Something went wrong.';
}

/** Failures the UI need not report: superseded requests, and 401 (which redirects to /login). */
export function isSilent(error: unknown): boolean {
  if (error instanceof ApiError) return error.status === 401;
  return error instanceof DOMException && error.name === 'AbortError';
}

function detailOf(body: unknown, status: number): string {
  if (typeof body === 'object' && body !== null && 'detail' in body) {
    if (typeof body.detail === 'string' && body.detail.trim()) return body.detail;
  }
  if (status === 404) return 'JKU Hub does not know this item (404).';
  // What a proxy answers for a backend that is down.
  if (status === 502 || status === 504) return `Cannot reach JKU Hub (${status}). Is it running?`;
  if (status >= 500) return `JKU Hub had an internal error (${status}).`;
  return `JKU Hub rejected the request (${status}).`;
}

export interface RequestOptions {
  method?: 'GET' | 'POST' | 'PATCH' | 'DELETE';
  body?: object;
  signal?: AbortSignal;
  handle401?: boolean;
  fetch?: FetchLike;
  /** How long to wait for an answer; TIMEOUT_MS unless given. */
  timeoutMs?: number;
}

export async function request(path: string, options: RequestOptions = {}): Promise<unknown> {
  const { method = 'GET', body, signal, handle401 = true } = options;
  const doFetch: FetchLike = options.fetch ?? ((input, init) => globalThis.fetch(input, init));
  const timeout = AbortSignal.timeout(options.timeoutMs ?? TIMEOUT_MS);

  const init: RequestInit = {
    method,
    credentials: 'same-origin',
    cache: 'no-store',
    headers: { Accept: 'application/json' },
    signal: signal ? AbortSignal.any([signal, timeout]) : timeout,
  };
  if (method !== 'GET') {
    // The backend requires this header on every state-changing request.
    init.headers = { Accept: 'application/json', 'Content-Type': 'application/json' };
    init.body = JSON.stringify(body ?? {});
  }

  let response: Response;
  let text: string;
  let saved: string | null;
  try {
    response = await doFetch(path, init);
    saved = response.headers.get(SAVED_AT_HEADER);
    // A kept answer is old, so its Date header must not set the clock.
    const date = saved === null ? response.headers.get('Date') : null;
    if (date) onServerDate(date);
    text = await response.text();
  } catch (error) {
    if (signal?.aborted) throw new DOMException('Request superseded', 'AbortError');
    if (timeout.aborted) throw new ApiError('JKU Hub did not answer in time.', 0);
    console.warn('Request failed:', path, error);
    if (method !== 'GET') throw new ApiError(OFFLINE_ACTION, 0);
    throw new ApiError('Cannot reach JKU Hub. Is the backend running?', 0);
  }
  onAnswer({ method, path, savedAt: saved });

  let parsed: unknown = null;
  let isJson = true;
  if (text) {
    try {
      parsed = JSON.parse(text);
    } catch {
      isJson = false;
    }
  }

  if (!response.ok) {
    if (response.status === 401 && handle401) onUnauthorized();
    throw new ApiError(detailOf(isJson ? parsed : null, response.status), response.status);
  }
  if (!isJson) throw new ApiError(BAD_ANSWER, 0);
  if (saved !== null && typeof parsed === 'object' && parsed !== null) {
    savedAnswers.set(parsed, saved);
  }
  return parsed;
}

type Guard = (value: unknown) => boolean;

const isArray: Guard = (value) => Array.isArray(value);

const hasKeys =
  (...keys: string[]): Guard =>
  (value) =>
    typeof value === 'object' &&
    value !== null &&
    !Array.isArray(value) &&
    keys.every((key) => key in value);

/** Cheap shape check so that a wrong answer becomes an error message, not a broken page. */
async function fetchAs<T>(guard: Guard, path: string, options: RequestOptions = {}): Promise<T> {
  const value = await request(path, options);
  if (!guard(value)) throw new ApiError(BAD_ANSWER, 0);
  return value as T;
}

function withSignal(signal: AbortSignal | undefined): RequestOptions {
  return signal ? { signal } : {};
}

async function post(path: string, body: object = {}, options: RequestOptions = {}): Promise<void> {
  await request(path, { ...options, method: 'POST', body });
}

const isSession = hasKeys('id', 'started_at', 'ended_at', 'minutes');

const isChatTurn: Guard = (value) =>
  hasKeys('role', 'text', 'at')(value) &&
  ((value as { role: unknown }).role === 'user' ||
    ((value as { role: unknown }).role === 'assistant' &&
      Array.isArray((value as { tools: unknown }).tools)));

/** The chunks of an answer's body; reading stops, and the connection closes, with the loop. */
async function* chunksOf(body: ReadableStream<Uint8Array>): AsyncGenerator<Uint8Array> {
  const reader = body.getReader();
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) return;
      yield value;
    }
  } finally {
    // Ends the connection when the reader stopped early; nothing to do after the end.
    reader.cancel().catch(() => {});
  }
}

/**
 * Asks Claude. The answer streams in as events: the promise resolves once the answer has begun,
 * and the iteration ends after `done`, or simply ends once `signal` is aborted, which closes the
 * connection (JKU Hub then keeps the question and drops the partial answer). Rejects like any
 * other request when no answer begins, e.g. 409 when the chat is not set up or busy.
 */
async function askChat(body: AskBody, signal: AbortSignal): Promise<AsyncIterable<ChatEvent>> {
  const path = '/api/chat/ask';
  // Only until the answer begins: writing it may take minutes.
  const timeout = new AbortController();
  const timer = setTimeout(() => timeout.abort(), TIMEOUT_MS);
  let response: Response;
  try {
    response = await globalThis.fetch(path, {
      method: 'POST',
      credentials: 'same-origin',
      cache: 'no-store',
      headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
      signal: AbortSignal.any([signal, timeout.signal]),
    });
  } catch (error) {
    if (signal.aborted) throw new DOMException('Request superseded', 'AbortError');
    if (timeout.signal.aborted) throw new ApiError('JKU Hub did not answer in time.', 0);
    console.warn('Request failed:', path, error);
    throw new ApiError(OFFLINE_ACTION, 0);
  } finally {
    clearTimeout(timer);
  }
  const date = response.headers.get('Date');
  if (date) onServerDate(date);
  onAnswer({ method: 'POST', path, savedAt: null });

  if (!response.ok) {
    let parsed: unknown = null;
    try {
      parsed = JSON.parse(await response.text());
    } catch {
      // Not JSON, or not readable: the status says enough.
    }
    if (response.status === 401) onUnauthorized();
    throw new ApiError(detailOf(parsed, response.status), response.status);
  }
  const chunks = response.body ? chunksOf(response.body) : (async function* () {})();
  return parseNdjson(chunks, signal);
}

export const api = {
  session: () =>
    fetchAs<SessionInfo>(hasKeys('authenticated', 'password_set'), '/api/session', {
      handle401: false,
    }),

  login: (password: string) => post('/api/login', { password }, { handle401: false }),

  logout: () => post('/api/logout'),

  today: (signal?: AbortSignal) =>
    fetchAs<TodayResponse>(
      hasKeys('now', 'today', 'deadlines_72h', 'new_since_last_visit'),
      '/api/today',
      withSignal(signal),
    ),

  visit: () => post('/api/visit'),

  week: (start: string, signal?: AbortSignal) =>
    fetchAs<WeekResponse>(
      hasKeys('week_start', 'days', 'changes'),
      `/api/week?start=${encodeURIComponent(start)}`,
      withSignal(signal),
    ),

  deadlines: (includeDone: boolean, includeHidden: boolean, signal?: AbortSignal) =>
    fetchAs<Deadline[]>(
      isArray,
      `/api/deadlines?include_done=${includeDone}&include_hidden=${includeHidden}`,
      withSignal(signal),
    ),

  patchDeadline: (id: number, patch: DeadlinePatch) =>
    fetchAs<Deadline>(hasKeys('id', 'done', 'hidden'), `/api/deadlines/${id}`, {
      method: 'PATCH',
      body: patch,
    }),

  connectors: (signal?: AbortSignal) =>
    fetchAs<Connector[]>(isArray, '/api/connectors', withSignal(signal)),

  sync: (connector?: string) =>
    fetchAs<SyncResponse>(hasKeys('started'), '/api/sync', {
      method: 'POST',
      body: connector ? { connector } : {},
    }),

  relogin: () => post('/api/auth/relogin'),

  grades: (signal?: AbortSignal) =>
    fetchAs<GradesResponse>(
      hasKeys('grades', 'average', 'average_by_term'),
      '/api/grades',
      withSignal(signal),
    ),

  progress: (signal?: AbortSignal) =>
    fetchAs<Progress>(
      hasKeys('ects_done', 'modules', 'unmatched'),
      '/api/progress',
      withSignal(signal),
    ),

  exams: (past: boolean, signal?: AbortSignal) =>
    fetchAs<ExamsResponse>(
      hasKeys('exams', 'term_dates'),
      `/api/exams?past=${past}`,
      withSignal(signal),
    ),

  courses: (term: string | null, signal?: AbortSignal) =>
    fetchAs<CoursesResponse>(
      hasKeys('terms', 'courses'),
      term === null ? '/api/courses' : `/api/courses?term=${encodeURIComponent(term)}`,
      withSignal(signal),
    ),

  course: (key: string, signal?: AbortSignal) =>
    fetchAs<CourseDetail>(
      hasKeys('key', 'title', 'events', 'exams', 'deadlines', 'grades', 'sections'),
      `/api/courses/${encodeURIComponent(key)}`,
      withSignal(signal),
    ),

  news: (before: number | null, signal?: AbortSignal) =>
    fetchAs<NewsResponse>(
      hasKeys('changes', 'next_before'),
      `/api/news?${before === null ? '' : `before=${before}&`}limit=${NEWS_PAGE}`,
      withSignal(signal),
    ),

  search: (query: string, signal?: AbortSignal) =>
    fetchAs<SearchHit[]>(isArray, `/api/search?q=${encodeURIComponent(query)}`, withSignal(signal)),

  // -- milestone 3 -----------------------------------------------------------------------------

  mensa: (signal?: AbortSignal) =>
    fetchAs<MensaResponse>(hasKeys('restaurants', 'as_of'), '/api/mensa', withSignal(signal)),

  rooms: (signal?: AbortSignal) =>
    fetchAs<RoomsResponse>(hasKeys('halls', 'buildings'), '/api/rooms', withSignal(signal)),

  /** null: JKU Hub does not know this room. */
  lookupRoom: (query: string, signal?: AbortSignal) =>
    fetchAs<Room | null>(
      (value) => value === null || hasKeys('raw', 'code', 'building_name')(value),
      `/api/rooms/lookup?q=${encodeURIComponent(query)}`,
      withSignal(signal),
    ),

  planner: (signal?: AbortSignal) =>
    fetchAs<Planner>(
      hasKeys('current_term', 'terms', 'modules', 'by_term'),
      '/api/planner',
      withSignal(signal),
    ),

  plan: (body: PlanItemBody) =>
    fetchAs<{ id: number }>(hasKeys('id'), '/api/planner/items', { method: 'POST', body }),

  movePlan: async (id: number, term: string): Promise<void> => {
    await request(`/api/planner/items/${id}`, { method: 'PATCH', body: { term } });
  },

  removePlan: async (id: number): Promise<void> => {
    await request(`/api/planner/items/${id}`, { method: 'DELETE' });
  },

  courseInfo: (pageId: number, signal?: AbortSignal) =>
    fetchAs<CourseInfo>(
      hasKeys('page_id', 'title', 'url', 'fields', 'prerequisites'),
      `/api/planner/courses/${pageId}`,
      withSignal(signal),
    ),

  timer: (signal?: AbortSignal) =>
    fetchAs<Timer>(
      hasKeys('running', 'today_minutes', 'week', 'by_course', 'sessions'),
      '/api/timer',
      withSignal(signal),
    ),

  startTimer: (body: StartBody) =>
    fetchAs<StudySession>(isSession, '/api/timer/start', { method: 'POST', body }),

  stopTimer: () =>
    fetchAs<StudySession>(isSession, '/api/timer/stop', { method: 'POST', body: {} }),

  deleteSession: async (id: number): Promise<void> => {
    await request(`/api/timer/sessions/${id}`, { method: 'DELETE' });
  },

  // -- milestone 3, part 2 ---------------------------------------------------------------------

  settings: (signal?: AbortSignal) =>
    fetchAs<Settings>(
      (value) =>
        hasKeys('feed', 'notifications', 'moodle_content')(value) &&
        hasKeys('enabled', 'path')((value as Settings).feed) &&
        hasKeys('configured', 'target', 'details')((value as Settings).notifications),
      '/api/settings',
      withSignal(signal),
    ),

  /** A new secret feed link; the old one stops working. Also switches the feed on. */
  rotateFeed: () =>
    fetchAs<{ path: string }>(
      (value) => hasKeys('path')(value) && typeof (value as { path: unknown }).path === 'string',
      '/api/feed/rotate',
      { method: 'POST', body: {} },
    ),

  disableFeed: () => post('/api/feed/disable'),

  testNotification: () => post('/api/notifications/test'),

  // -- Moodle file downloads -------------------------------------------------------------------

  courseFiles: (key: string, signal?: AbortSignal) =>
    fetchAs<CourseFilesResponse>(
      (value) =>
        hasKeys('courses', 'job', 'busy_with')(value) &&
        Array.isArray((value as CourseFilesResponse).courses) &&
        (value as CourseFilesResponse).courses.every(
          (course) => hasKeys('name', 'folder', 'files')(course) && Array.isArray(course.files),
        ),
      `/api/courses/${encodeURIComponent(key)}/files`,
      withSignal(signal),
    ),

  /**
   * Opens the Moodle page of each file and folder of the course, as a click would, and saves the
   * files. Sent only after the owner confirmed it in the dialog, which `confirm: true` states.
   */
  downloadFiles: (key: string, again: boolean) =>
    fetchAs<{ job: DownloadJob }>(
      (value) => hasKeys('job')(value) && hasKeys('id', 'state')((value as { job: unknown }).job),
      `/api/courses/${encodeURIComponent(key)}/files`,
      { method: 'POST', body: { confirm: true, again } },
    ),

  /** The running download stops after the current file. */
  stopDownload: () => post('/api/files/stop'),

  // -- Chat with Claude ------------------------------------------------------------------------

  chatStatus: (signal?: AbortSignal) =>
    fetchAs<ChatStatus>(
      (value) =>
        hasKeys('enabled', 'model', 'setup', 'usage_month')(value) &&
        hasKeys(
          'answers',
          'input_tokens',
          'output_tokens',
          'cache_read_tokens',
          'cache_write_tokens',
        )((value as ChatStatus).usage_month),
      '/api/chat',
      withSignal(signal),
    ),

  chatThreads: (signal?: AbortSignal) =>
    fetchAs<ChatThreadInfo[]>(
      (value) => Array.isArray(value) && value.every(hasKeys('id', 'title', 'updated_at')),
      '/api/chat/threads',
      withSignal(signal),
    ),

  chatThread: (id: number, signal?: AbortSignal) =>
    fetchAs<ChatThread>(
      (value) =>
        hasKeys('id', 'title', 'turns')(value) &&
        Array.isArray((value as ChatThread).turns) &&
        (value as ChatThread).turns.every(isChatTurn),
      `/api/chat/threads/${id}`,
      withSignal(signal),
    ),

  deleteChatThread: async (id: number): Promise<void> => {
    await request(`/api/chat/threads/${id}`, { method: 'DELETE' });
  },

  askChat,
};
