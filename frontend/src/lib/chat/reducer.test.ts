import { describe, expect, it } from 'vitest';
import type { ChatEvent, ChatThread } from '../api/types';
import { EMPTY_CHAT, reduce, type ChatAction, type ChatView } from './reducer';

const ASKED = '2030-11-27T10:00:00+01:00';
const LATER = '2030-11-27T10:00:05+01:00';

const run = (state: ChatView, ...actions: ChatAction[]): ChatView => actions.reduce(reduce, state);
const start = (question = 'What is for lunch?', at = ASKED): ChatAction => ({
  type: 'start',
  question,
  at,
});
const ev = (event: ChatEvent, at = LATER): ChatAction => ({ type: 'event', event, at });
const thread = ev({ type: 'thread', id: 7, title: 'Lunch' });
const text = (t: string) => ev({ type: 'text', text: t });
const tool = (label: string) => ev({ type: 'tool', label });
const notice = (t: string) => ev({ type: 'notice', text: t });
const error = (message: string) => ev({ type: 'error', message });
const done = ev({ type: 'done' });

const saved: ChatThread = {
  id: 7,
  title: 'Lunch',
  turns: [
    { role: 'user', text: 'Hi', at: '2030-11-26T09:00:00+01:00' },
    { role: 'assistant', text: 'Hello', tools: [], notice: null, at: '2030-11-26T09:00:02+01:00' },
  ],
};

describe('reduce', () => {
  it('starts with nothing', () => {
    expect(EMPTY_CHAT).toEqual({ threadId: null, title: '', turns: [], pending: null });
  });

  it('start: shows the question as being answered', () => {
    expect(run(EMPTY_CHAT, start()).pending).toEqual({
      question: 'What is for lunch?',
      at: ASKED,
      text: '',
      tools: [],
      notice: null,
      error: null,
      streaming: true,
      saved: false,
    });
  });

  it('start: refused while an answer streams', () => {
    const state = run(EMPTY_CHAT, start());
    expect(run(state, start('Other'))).toBe(state);
  });

  it('thread: names the thread and marks the question saved', () => {
    const state = run(EMPTY_CHAT, start(), thread);
    expect(state.threadId).toBe(7);
    expect(state.title).toBe('Lunch');
    expect(state.pending?.saved).toBe(true);
  });

  it('text: appends in order', () => {
    expect(run(EMPTY_CHAT, start(), text('Pa'), text('sta')).pending?.text).toBe('Pasta');
  });

  it('tool: each label once, in the order of first use', () => {
    const state = run(EMPTY_CHAT, start(), tool('Mensa'), tool('Rooms'), tool('Mensa'));
    expect(state.pending?.tools).toEqual(['Mensa', 'Rooms']);
  });

  it('notice: keeps the last one', () => {
    expect(run(EMPTY_CHAT, start(), notice('a'), notice('b')).pending?.notice).toBe('b');
  });

  it('done: the question and the answer become turns', () => {
    const state = run(
      EMPTY_CHAT,
      start(),
      thread,
      tool('Mensa'),
      text('Pasta'),
      notice('Old menu'),
      ev({ type: 'done' }, '2030-11-27T10:00:09+01:00'),
    );
    expect(state).toEqual({
      threadId: 7,
      title: 'Lunch',
      turns: [
        { role: 'user', text: 'What is for lunch?', at: ASKED },
        {
          role: 'assistant',
          text: 'Pasta',
          tools: ['Mensa'],
          notice: 'Old menu',
          at: '2030-11-27T10:00:09+01:00',
        },
      ],
      pending: null,
    });
  });

  it('done: adds to the turns already there', () => {
    const state = run(
      EMPTY_CHAT,
      { type: 'loaded', thread: saved },
      start(),
      thread,
      text('x'),
      done,
    );
    expect(state.turns).toHaveLength(4);
    expect(state.turns[2]).toEqual({ role: 'user', text: 'What is for lunch?', at: ASKED });
  });

  it('error: keeps the question, the partial answer and the error, no longer streaming', () => {
    const state = run(EMPTY_CHAT, start(), thread, text('Pas'), error('Overloaded'), done);
    expect(state.turns).toEqual([]);
    expect(state.pending).toMatchObject({
      question: 'What is for lunch?',
      text: 'Pas',
      error: 'Overloaded',
      streaming: false,
    });
  });

  it('error: ignores events after it', () => {
    const state = run(EMPTY_CHAT, start(), error('Overloaded'));
    expect(run(state, text('late'), done)).toBe(state);
  });

  it('start after an error: the saved question becomes a turn, the partial answer is dropped', () => {
    const state = run(
      EMPTY_CHAT,
      start(),
      thread,
      tool('Mensa'),
      text('Pas'),
      error('Overloaded'),
      done,
      start('What is for lunch?', LATER),
    );
    expect(state.turns).toEqual([{ role: 'user', text: 'What is for lunch?', at: ASKED }]);
    expect(state.pending).toMatchObject({ question: 'What is for lunch?', streaming: true });
  });

  it('start after an error without a partial answer: only the question becomes a turn', () => {
    const state = run(
      EMPTY_CHAT,
      start(),
      thread,
      error('Overloaded'),
      done,
      start('Again', LATER),
    );
    expect(state.turns).toEqual([{ role: 'user', text: 'What is for lunch?', at: ASKED }]);
  });

  it('start after a question JKU Hub never got: it is replaced', () => {
    const state = run(EMPTY_CHAT, start(), error('Busy'), done, start('Again', LATER));
    expect(state.turns).toEqual([]);
    expect(state.pending?.question).toBe('Again');
  });

  it('stopped: the question becomes a turn without an answer', () => {
    const state = run(EMPTY_CHAT, start(), thread, text('Pas'), { type: 'stopped', at: LATER });
    expect(state).toEqual({
      threadId: 7,
      title: 'Lunch',
      turns: [{ role: 'user', text: 'What is for lunch?', at: ASKED }],
      pending: null,
    });
  });

  it('stopped: changes nothing when no answer streams', () => {
    const failed = run(EMPTY_CHAT, start(), error('x'), done);
    expect(run(failed, { type: 'stopped', at: LATER })).toBe(failed);
    expect(run(EMPTY_CHAT, { type: 'stopped', at: LATER })).toBe(EMPTY_CHAT);
  });

  it('event: changes nothing when no answer streams', () => {
    expect(run(EMPTY_CHAT, text('x'), thread, done)).toBe(EMPTY_CHAT);
  });

  it('loaded: shows the thread as saved, replacing everything', () => {
    const state = run(EMPTY_CHAT, start(), text('x'), { type: 'loaded', thread: saved });
    expect(state).toEqual({ threadId: 7, title: 'Lunch', turns: saved.turns, pending: null });
  });
});
