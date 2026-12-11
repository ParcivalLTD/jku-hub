// What the chat shows: the turns of one thread and the question being answered.

import type { ChatEvent, ChatThread, ChatTurn } from '../api/types';

/** The question being answered, or the one whose answer failed. */
export interface PendingAnswer {
  question: string;
  /** When it was asked. */
  at: string;
  /** The answer so far. */
  text: string;
  /** Labels of the tools used, each once, in the order of first use. */
  tools: string[];
  notice: string | null;
  /** Why the answer failed; then `streaming` is false and the question can be asked again. */
  error: string | null;
  streaming: boolean;
  /** JKU Hub saved the question (its `thread` event arrived), and with it any partial answer. */
  saved: boolean;
}

export interface ChatView {
  /** null: a new chat, not saved yet. */
  threadId: number | null;
  title: string;
  turns: ChatTurn[];
  pending: PendingAnswer | null;
}

export type ChatAction =
  | { type: 'start'; question: string; at: string }
  | { type: 'event'; event: ChatEvent; at: string }
  | { type: 'stopped'; at: string }
  | { type: 'loaded'; thread: ChatThread };

export const EMPTY_CHAT: ChatView = { threadId: null, title: '', turns: [], pending: null };

/** The turns JKU Hub keeps of a failed answer: only the question; a partial answer is not saved. */
function savedTurns(pending: PendingAnswer): ChatTurn[] {
  return [{ role: 'user', text: pending.question, at: pending.at }];
}

function onEvent(state: ChatView, pending: PendingAnswer, event: ChatEvent, at: string): ChatView {
  switch (event.type) {
    case 'thread':
      return {
        ...state,
        threadId: event.id,
        title: event.title,
        pending: { ...pending, saved: true },
      };
    case 'tool':
      if (pending.tools.includes(event.label)) return state;
      return { ...state, pending: { ...pending, tools: [...pending.tools, event.label] } };
    case 'text':
      return { ...state, pending: { ...pending, text: pending.text + event.text } };
    case 'notice':
      return { ...state, pending: { ...pending, notice: event.text } };
    case 'error':
      return { ...state, pending: { ...pending, error: event.message, streaming: false } };
    case 'done': {
      const { question, text, tools, notice } = pending;
      const turns: ChatTurn[] = [
        ...state.turns,
        { role: 'user', text: question, at: pending.at },
        { role: 'assistant', text, tools, notice, at },
      ];
      return { ...state, turns, pending: null };
    }
  }
}

export function reduce(state: ChatView, action: ChatAction): ChatView {
  const { pending } = state;
  switch (action.type) {
    case 'start': {
      if (pending?.streaming) return state;
      // A failed answer stays as JKU Hub saved it; one it never got is replaced.
      const turns = pending?.saved ? [...state.turns, ...savedTurns(pending)] : state.turns;
      return {
        ...state,
        turns,
        pending: {
          question: action.question,
          at: action.at,
          text: '',
          tools: [],
          notice: null,
          error: null,
          streaming: true,
          saved: false,
        },
      };
    }
    case 'event':
      // A failed answer only waits for its `done`, which changes nothing.
      if (!pending?.streaming) return state;
      return onEvent(state, pending, action.event, action.at);
    case 'stopped': {
      if (!pending?.streaming) return state;
      // JKU Hub drops the partial answer and keeps the question.
      const question: ChatTurn = { role: 'user', text: pending.question, at: pending.at };
      return { ...state, turns: [...state.turns, question], pending: null };
    }
    case 'loaded': {
      const { id, title, turns } = action.thread;
      return { threadId: id, title, turns, pending: null };
    }
  }
}
