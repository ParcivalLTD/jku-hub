import { describe, expect, it } from 'vitest';
import type { ChatEvent } from '../api/types';
import { BAD_EVENT, parseNdjson, STOPPED, toEvent } from './ndjson';

const bytes = (text: string): Uint8Array => new TextEncoder().encode(text);

// eslint-disable-next-line @typescript-eslint/require-await -- an async source, as fetch gives
async function* from(...chunks: (Uint8Array | string)[]): AsyncGenerator<Uint8Array | string> {
  yield* chunks;
}

async function collect(
  source: AsyncIterable<Uint8Array | string>,
  signal?: AbortSignal,
): Promise<ChatEvent[]> {
  const events: ChatEvent[] = [];
  for await (const event of parseNdjson(source, signal)) events.push(event);
  return events;
}

const THREAD = '{"type":"thread","id":7,"title":"Mensa"}';
const DONE = '{"type":"done"}';

describe('parseNdjson', () => {
  it('reads one event per line, in order, and ends with done', async () => {
    const text = `${THREAD}\n{"type":"tool","label":"Mensa menu"}\n{"type":"text","text":"Pasta"}\n{"type":"notice","text":"Old menu"}\n${DONE}\n`;
    expect(await collect(from(text))).toEqual([
      { type: 'thread', id: 7, title: 'Mensa' },
      { type: 'tool', label: 'Mensa menu' },
      { type: 'text', text: 'Pasta' },
      { type: 'notice', text: 'Old menu' },
      { type: 'done' },
    ]);
  });

  it('joins a line split across chunks', async () => {
    const text = `${THREAD}\n{"type":"text","text":"Hello"}\n${DONE}\n`;
    const chunks = [...text].map((char) => bytes(char));
    expect(await collect(from(...chunks))).toEqual([
      { type: 'thread', id: 7, title: 'Mensa' },
      { type: 'text', text: 'Hello' },
      { type: 'done' },
    ]);
  });

  it('joins a character split across chunks', async () => {
    const line = bytes('{"type":"text","text":"Grüße €"}\n');
    // "ü" is 2 bytes and "€" is 3: cut inside both.
    const at = [...line].findIndex((byte) => byte >= 0x80) + 1;
    const euro = line.length - 4;
    const chunks = [line.slice(0, at), line.slice(at, euro), line.slice(euro), bytes(DONE)];
    expect(await collect(from(...chunks))).toEqual([
      { type: 'text', text: 'Grüße €' },
      { type: 'done' },
    ]);
  });

  it('takes CRLF, blank lines and a last line without a newline', async () => {
    const text = `\r\n${THREAD}\r\n\r\n  \n{"type":"text","text":"a"}\r\n${DONE}`;
    expect(await collect(from(text))).toEqual([
      { type: 'thread', id: 7, title: 'Mensa' },
      { type: 'text', text: 'a' },
      { type: 'done' },
    ]);
  });

  it('passes on an error of the server and its done', async () => {
    const text = `${THREAD}\n{"type":"text","text":"Par"}\n{"type":"error","message":"Overloaded"}\n${DONE}\n`;
    expect((await collect(from(text))).slice(-2)).toEqual([
      { type: 'error', message: 'Overloaded' },
      { type: 'done' },
    ]);
  });

  it('ignores whatever follows done', async () => {
    expect(await collect(from(`${DONE}\n{"type":"text","text":"late"}\n`))).toEqual([
      { type: 'done' },
    ]);
  });

  it.each([
    ['not JSON', '<html>'],
    ['an unknown type', '{"type":"image","url":"x"}'],
    ['a wrong field', '{"type":"text","text":3}'],
    ['a thread without an id', '{"type":"thread","title":"x"}'],
    ['an array', '[1]'],
  ])('stops at %s with one error and done', async (_name, line) => {
    const text = `${THREAD}\n${line}\n{"type":"text","text":"after"}\n${DONE}\n`;
    expect(await collect(from(text))).toEqual([
      { type: 'thread', id: 7, title: 'Mensa' },
      { type: 'error', message: BAD_EVENT },
      { type: 'done' },
    ]);
  });

  it('reports an end without done', async () => {
    expect(await collect(from(`${THREAD}\n{"type":"text","text":"Pa`))).toEqual([
      { type: 'thread', id: 7, title: 'Mensa' },
      { type: 'error', message: STOPPED },
      { type: 'done' },
    ]);
  });

  it('does not report twice when the server already sent an error', async () => {
    expect(await collect(from(`${THREAD}\n{"type":"error","message":"Overloaded"}\n`))).toEqual([
      { type: 'thread', id: 7, title: 'Mensa' },
      { type: 'error', message: 'Overloaded' },
      { type: 'done' },
    ]);
  });

  it('reports a failing source instead of throwing', async () => {
    // eslint-disable-next-line @typescript-eslint/require-await -- an async source, as fetch gives
    async function* failing(): AsyncGenerator<string> {
      yield `${THREAD}\n`;
      throw new TypeError('network error');
    }
    expect(await collect(failing())).toEqual([
      { type: 'thread', id: 7, title: 'Mensa' },
      { type: 'error', message: STOPPED },
      { type: 'done' },
    ]);
  });

  it('simply ends, without an error, once the reader aborted', async () => {
    const controller = new AbortController();
    // eslint-disable-next-line @typescript-eslint/require-await -- an async source, as fetch gives
    async function* aborted(): AsyncGenerator<string> {
      yield `${THREAD}\n{"type":"text","text":"a"}\n`;
      controller.abort();
      throw new DOMException('aborted', 'AbortError');
    }
    expect(await collect(aborted(), controller.signal)).toEqual([
      { type: 'thread', id: 7, title: 'Mensa' },
      { type: 'text', text: 'a' },
    ]);
  });

  it('yields nothing more once aborted, even from a chunk already read', async () => {
    const controller = new AbortController();
    const seen: ChatEvent[] = [];
    for await (const event of parseNdjson(
      from(`${THREAD}\n{"type":"text","text":"a"}\n`),
      controller.signal,
    )) {
      seen.push(event);
      controller.abort();
    }
    expect(seen).toEqual([{ type: 'thread', id: 7, title: 'Mensa' }]);
  });

  it('closes the source when the reader stops early', async () => {
    let closed = false;
    // eslint-disable-next-line @typescript-eslint/require-await -- an async source, as fetch gives
    async function* source(): AsyncGenerator<string> {
      try {
        yield `${THREAD}\n`;
        yield `{"type":"text","text":"a"}\n`;
      } finally {
        closed = true;
      }
    }
    for await (const event of parseNdjson(source())) {
      expect(event.type).toBe('thread');
      break;
    }
    expect(closed).toBe(true);
  });
});

describe('toEvent', () => {
  it('keeps extra fields of a known event', () => {
    expect(toEvent('{"type":"done","extra":1}')).toEqual({ type: 'done', extra: 1 });
  });

  it('refuses a thread id that is not a whole number', () => {
    expect(toEvent('{"type":"thread","id":"7","title":"x"}')).toBeNull();
    expect(toEvent('{"type":"thread","id":1.5,"title":"x"}')).toBeNull();
  });
});
