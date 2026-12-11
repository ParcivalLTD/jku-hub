import { describe, expect, it } from 'vitest';
import type { ChatStatus, Deadline, TodayResponse } from './api/types';
import { EMPTY_CHAT, type ChatView } from './chat/reducer';
import {
  answerAnnouncement,
  assistantOffReason,
  composerAction,
  dueQuestion,
  dueSoon,
  glance,
  greeting,
  isAtBottom,
  liveToolChips,
  longDate,
  newsQuestion,
  nextClassQuestion,
  questionCounter,
  toolSummary,
} from './ask';

// 10:00 in Vienna (UTC+1 in December).
const NOW = '2030-12-02T09:00:00Z';

const deadline = (id: number, due: string, extra: Partial<Deadline> = {}): Deadline => ({
  id,
  title: `D${id}`,
  module: 'assign',
  course_name: null,
  lva_nrs: [],
  due,
  url: null,
  done: false,
  hidden: false,
  overdue: false,
  moodle_open: true,
  first_seen_at: NOW,
  source: 'moodle',
  course_key: null,
  ...extra,
});

describe('greeting', () => {
  it.each([
    ['2030-12-02T04:30:00Z', 'Good morning'], // 05:30
    ['2030-12-02T10:59:00Z', 'Good morning'], // 11:59
    ['2030-12-02T11:00:00Z', 'Good afternoon'], // 12:00
    ['2030-12-02T17:00:00Z', 'Good evening'], // 18:00
    ['2030-12-02T22:00:00Z', 'Good night'], // 23:00
    ['2030-12-02T02:00:00Z', 'Good night'], // 03:00
  ])('%s → %s, by the Vienna clock', (at, expected) => {
    expect(greeting(at)).toBe(expected);
  });
});

describe('composerAction', () => {
  const key = (over: Partial<Parameters<typeof composerAction>[0]> = {}) =>
    composerAction({ key: 'Enter', shiftKey: false, isComposing: false, ...over });

  it('sends on Enter', () => expect(key()).toBe('send'));
  it('leaves Shift+Enter to make a newline', () => expect(key({ shiftKey: true })).toBe('default'));
  it('leaves Enter to an input method that is composing', () => {
    expect(key({ isComposing: true })).toBe('default');
    expect(key({ keyCode: 229 })).toBe('default');
  });
  it('ignores other keys', () => expect(key({ key: 'a' })).toBe('default'));
});

describe('questionCounter', () => {
  it('is hidden until near the limit', () => {
    expect(questionCounter(3599)).toBeNull();
    expect(questionCounter(3812)).toBe('3,812 / 4,000');
  });
});

describe('isAtBottom', () => {
  it('follows within the slack and not beyond it', () => {
    expect(isAtBottom({ scrollTop: 560, scrollHeight: 1000, clientHeight: 400 })).toBe(true);
    expect(isAtBottom({ scrollTop: 500, scrollHeight: 1000, clientHeight: 400 })).toBe(false);
    expect(isAtBottom({ scrollTop: 0, scrollHeight: 300, clientHeight: 400 })).toBe(true);
  });
});

describe('tool chips', () => {
  it('summarises the tools of a finished answer', () => {
    expect(toolSummary(['Deadlines', 'Exams'])).toBe('Read: Deadlines, Exams');
    expect(toolSummary([])).toBeNull();
  });

  it('marks only the latest tool as being read', () => {
    expect(liveToolChips(['Week', 'Deadlines'], true)).toEqual([
      { label: 'Week', active: false },
      { label: 'Reading Deadlines…', active: true },
    ]);
    expect(liveToolChips(['Week'], false)).toEqual([{ label: 'Week', active: false }]);
  });
});

describe('dueSoon', () => {
  it('counts open items due in the next 72 hours, soonest first, and lists the first three', () => {
    const list = [
      deadline(1, '2030-12-04T22:59:00Z'),
      deadline(2, '2030-12-02T12:00:00Z'),
      deadline(3, '2030-12-03T12:00:00Z', { done: true }),
      deadline(4, '2030-12-03T13:00:00Z', { hidden: true }),
      deadline(5, '2030-12-05T10:00:00Z'), // after 72 hours
      deadline(6, '2030-12-01T10:00:00Z'), // past
      deadline(7, '2030-12-03T08:00:00Z'),
      deadline(8, '2030-12-04T08:00:00Z'),
    ];
    const due = dueSoon(list, NOW);
    expect(due.count).toBe(4);
    expect(due.first.map((d) => d.id)).toEqual([2, 7, 8]);
  });
});

describe('glance', () => {
  it('takes everything from the one Today answer', () => {
    const answer: TodayResponse = {
      now: NOW,
      next_event: null,
      minutes_until_next: null,
      today: [],
      deadlines_72h: [deadline(1, '2030-12-02T20:00:00Z')],
      new_since_last_visit: { changes: [], deadlines: [deadline(9, '2030-12-20T10:00:00Z')] },
      last_visit_at: null,
    };
    expect(glance(answer, NOW)).toEqual({
      due: { count: 1, first: [answer.deadlines_72h[0]] },
      news: 1,
    });
  });
});

describe('longDate', () => {
  it.each([
    ['2026-12-10', 'Thursday, 10 December'],
    ['2027-01-01', 'Friday, 1 January'],
    ['nonsense', ''],
  ])('%s is %s', (key, expected) => {
    expect(longDate(key)).toBe(expected);
  });
});

describe('glance card questions', () => {
  it('asks about the class by its name, now or next', () => {
    expect(nextClassQuestion({ title: 'Algorithms' }, false)).toBe(
      'Tell me about my next class: Algorithms',
    );
    expect(nextClassQuestion({ title: 'Algorithms' }, true)).toBe(
      'Tell me about the class I have now: Algorithms',
    );
    expect(nextClassQuestion(null, false)).toBe('When is my next class?');
  });

  it('asks about the soonest deadline by its name', () => {
    const one = deadline(1, '2030-12-02T20:00:00Z');
    const two = deadline(2, '2030-12-03T20:00:00Z');
    expect(dueQuestion({ count: 1, first: [one] })).toBe('Tell me about my deadline: D1');
    expect(dueQuestion({ count: 2, first: [one, two] })).toBe(
      "Tell me about what's due in the next 72 hours, starting with D1",
    );
    expect(dueQuestion({ count: 0, first: [] })).toBe("What's due this week?");
  });

  it('asks what is new', () => {
    expect(newsQuestion(3)).toBe("What's new since my last visit to Today?");
    expect(newsQuestion(0)).toBe("What's new in my courses?");
  });
});

describe('assistantOffReason', () => {
  const status = (enabled: boolean, setup: string | null): ChatStatus => ({
    enabled,
    model: 'm',
    setup,
    usage_month: {
      answers: 0,
      input_tokens: 0,
      output_tokens: 0,
      cache_read_tokens: 0,
      cache_write_tokens: 0,
    },
  });

  it('is null while the assistant is on or not known yet', () => {
    expect(assistantOffReason(null)).toBeNull();
    expect(assistantOffReason(status(true, null))).toBeNull();
  });

  it('says what is missing, or falls back to the key', () => {
    expect(assistantOffReason(status(false, 'Set a key.'))).toBe('Set a key.');
    expect(assistantOffReason(status(false, null))).toMatch(/Anthropic API key/);
  });
});

describe('answerAnnouncement', () => {
  const finished = (notice: string | null): ChatView => ({
    ...EMPTY_CHAT,
    threadId: 1,
    turns: [
      { role: 'user', text: 'Q', at: 'x' },
      { role: 'assistant', text: 'A', tools: [], notice, at: 'y' },
    ],
  });

  it('says the answer is complete', () => {
    expect(answerAnnouncement(finished(null))).toBe('Answer complete');
  });

  it('announces the notice of a refusal or cut-off answer instead', () => {
    expect(answerAnnouncement(finished('Claude declined to answer.'))).toBe(
      'Claude declined to answer.',
    );
  });

  it('announces a failure and a stop', () => {
    const pending = {
      question: 'Q',
      at: 'x',
      text: '',
      tools: [],
      notice: null,
      error: 'Boom',
      streaming: false,
      saved: true,
    };
    expect(answerAnnouncement({ ...EMPTY_CHAT, pending })).toBe('The answer failed. Boom');
    expect(
      answerAnnouncement({ ...EMPTY_CHAT, turns: [{ role: 'user', text: 'Q', at: 'x' }] }),
    ).toBe('Stopped');
  });
});
