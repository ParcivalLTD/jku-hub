// The answer stream of POST /api/chat/ask: one JSON event per line (application/x-ndjson).

import type { ChatEvent } from '../api/types';

/** A line that is not an event this page knows. */
export const BAD_EVENT = 'JKU Hub sent an answer this page does not understand.';
/** The stream failed, or ended before its last event. */
export const STOPPED = 'The answer stopped unexpectedly.';

const isObject = (value: unknown): value is Record<string, unknown> =>
  typeof value === 'object' && value !== null && !Array.isArray(value);

/** The event on this line, or null when it is not one this page knows. */
export function toEvent(line: string): ChatEvent | null {
  let value: unknown;
  try {
    value = JSON.parse(line);
  } catch {
    return null;
  }
  if (!isObject(value)) return null;
  const text = (key: string): boolean => typeof value[key] === 'string';
  switch (value['type']) {
    case 'thread':
      return Number.isInteger(value['id']) && text('title') ? (value as ChatEvent) : null;
    case 'tool':
      return text('label') ? (value as ChatEvent) : null;
    case 'text':
    case 'notice':
      return text('text') ? (value as ChatEvent) : null;
    case 'error':
      return text('message') ? (value as ChatEvent) : null;
    case 'done':
      return value as ChatEvent;
    default:
      return null;
  }
}

/**
 * The events of a stream of chunks. Lines may be split anywhere, also inside a character. Ends
 * with `done`, and never throws: a line it does not understand, a failing source or one that ends
 * early become an `error` event and `done`. Once `signal` is aborted it simply ends, without an
 * error, because the reader stopped it.
 */
export async function* parseNdjson(
  source: AsyncIterable<Uint8Array | string>,
  signal?: AbortSignal,
): AsyncGenerator<ChatEvent> {
  const decoder = new TextDecoder();
  // The start of a line whose end is in a later chunk.
  let rest = '';

  /** Every line; `last` is the one after the last newline, which may have been cut off. */
  async function* lines(): AsyncGenerator<{ text: string; last: boolean }> {
    for await (const chunk of source) {
      rest += typeof chunk === 'string' ? chunk : decoder.decode(chunk, { stream: true });
      const parts = rest.split('\n');
      rest = parts.pop() ?? '';
      for (const text of parts) yield { text, last: false };
    }
    yield { text: rest + decoder.decode(), last: true };
  }

  let failed = false;
  try {
    for await (const { text, last } of lines()) {
      if (signal?.aborted) return;
      const line = text.endsWith('\r') ? text.slice(0, -1) : text;
      if (line.trim() === '') continue;
      const event = toEvent(line);
      // A last line that does not parse was cut off: the stream ended early.
      if (event === null && last) break;
      if (event === null) {
        yield { type: 'error', message: BAD_EVENT };
        yield { type: 'done' };
        return;
      }
      yield event;
      if (event.type === 'done') return;
      if (event.type === 'error') failed = true;
    }
  } catch {
    // Reported below, unless the reader stopped the stream.
  }
  if (signal?.aborted) return;
  // An error the server sent already says what went wrong.
  if (!failed) yield { type: 'error', message: STOPPED };
  yield { type: 'done' };
}
