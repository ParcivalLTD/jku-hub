// The chat with Claude as the pages show it: greeting, glance cards, composer keys, scrolling.

import type { ChatStatus, Deadline, HubEvent, News, TodayResponse } from './api/types';
import type { ChatView } from './chat/reducer';
import { isDateKey, minutesOfDay, toMs, weekdayName, type Instant } from './time';

/** "Good morning" and so on, by the hour on the Vienna wall clock. */
export function greeting(now: Instant): string {
  const hour = Math.floor(minutesOfDay(now) / 60);
  if (hour >= 5 && hour < 12) return 'Good morning';
  if (hour >= 12 && hour < 18) return 'Good afternoon';
  if (hour >= 18 && hour < 23) return 'Good evening';
  return 'Good night';
}

const MONTHS_LONG = [
  'January',
  'February',
  'March',
  'April',
  'May',
  'June',
  'July',
  'August',
  'September',
  'October',
  'November',
  'December',
] as const;

/** "Thursday, 11 December": the date over the greeting, for a Vienna date key. */
export function longDate(key: string): string {
  if (!isDateKey(key)) return '';
  const month = MONTHS_LONG[Number(key.slice(5, 7)) - 1] ?? '';
  return `${weekdayName(key, 'long')}, ${Number(key.slice(8, 10))} ${month}`;
}

export const SUGGESTIONS = [
  'What do I have today?',
  "What's due this week?",
  'Plan my week',
  'When is my next exam?',
  'How many ECTS do I have so far?',
  "What's new in my courses?",
  "What's in the Mensa today?",
] as const;

/** The longest question JKU Hub accepts. */
export const MAX_QUESTION = 4000;
/** The counter shows from this many characters on. */
export const COUNTER_FROM = 3600;

/** "3,812 / 4,000" near the limit, otherwise null. */
export function questionCounter(length: number): string | null {
  if (length < COUNTER_FROM) return null;
  const format = new Intl.NumberFormat('en-GB');
  return `${format.format(length)} / ${format.format(MAX_QUESTION)}`;
}

export interface ComposerKey {
  key: string;
  shiftKey: boolean;
  isComposing: boolean;
  /** 229 while an input method is composing, in browsers that end composition before keydown. */
  keyCode?: number;
}

/** Enter sends; Shift+Enter, and Enter that confirms an input method's text, do what they do. */
export function composerAction(event: ComposerKey): 'send' | 'default' {
  if (event.key !== 'Enter' || event.shiftKey) return 'default';
  if (event.isComposing || event.keyCode === 229) return 'default';
  return 'send';
}

export interface ScrollMetrics {
  scrollTop: number;
  scrollHeight: number;
  clientHeight: number;
}

/** Near enough to the bottom to keep following new text. */
export function isAtBottom(metrics: ScrollMetrics, slack = 40): boolean {
  return metrics.scrollHeight - metrics.scrollTop - metrics.clientHeight <= slack;
}

/** "Read: Deadlines, Exams" under a finished answer; null when no tool was used. */
export function toolSummary(tools: readonly string[]): string | null {
  return tools.length > 0 ? `Read: ${tools.join(', ')}` : null;
}

export interface ToolChip {
  label: string;
  active: boolean;
}

/** The tools of the answer being written; the latest is "Reading …" while `active`. */
export function liveToolChips(tools: readonly string[], active: boolean): ToolChip[] {
  return tools.map((tool, i) =>
    active && i === tools.length - 1
      ? { label: `Reading ${tool}…`, active: true }
      : { label: tool, active: false },
  );
}

export interface DueGlance {
  count: number;
  first: Deadline[];
}

/** Open deadlines due within `hours`, soonest first: their number and the first `take`. */
export function dueSoon(
  deadlines: readonly Deadline[],
  now: Instant,
  hours = 72,
  take = 3,
): DueGlance {
  const from = toMs(now);
  const until = from + hours * 3_600_000;
  const open = deadlines
    .filter((d) => !d.done && !d.hidden)
    .filter((d) => {
      const due = toMs(d.due);
      return due >= from && due <= until;
    })
    .sort((a, b) => toMs(a.due) - toMs(b.due) || a.id - b.id);
  return { count: open.length, first: open.slice(0, take) };
}

/** How many items "New since your last visit" lists. */
export function newCount(news: News): number {
  return news.changes.length + news.deadlines.length;
}

export interface Glance {
  due: DueGlance;
  news: number;
}

/** The glance cards on the home page, all from one GET /api/today answer. */
export function glance(today: TodayResponse, now: Instant, news: News | null = null): Glance {
  return {
    due: dueSoon(today.deadlines_72h, now),
    news: newCount(news ?? today.new_since_last_visit),
  };
}

// -- what the glance cards ask when they are pressed ------------------------------------------

/** The class card: about the class that is on now or comes next, by its name. */
export function nextClassQuestion(event: Pick<HubEvent, 'title'> | null, running: boolean): string {
  if (!event) return 'When is my next class?';
  return running
    ? `Tell me about the class I have now: ${event.title}`
    : `Tell me about my next class: ${event.title}`;
}

/** The due card: about what is due in the next 72 hours, from the soonest by its name. */
export function dueQuestion(due: DueGlance): string {
  const first = due.first[0];
  if (!first) return "What's due this week?";
  if (due.count === 1) return `Tell me about my deadline: ${first.title}`;
  return `Tell me about what's due in the next 72 hours, starting with ${first.title}`;
}

/** The news card: about what changed since the last visit to Today. */
export function newsQuestion(count: number): string {
  return count === 0 ? "What's new in my courses?" : "What's new since my last visit to Today?";
}

/** Why asking is not possible: the assistant is off. Null while it is on or not known yet. */
export function assistantOffReason(status: ChatStatus | null): string | null {
  if (status?.enabled !== false) return null;
  return (
    status.setup ??
    'The assistant is off until an Anthropic API key is stored with jku-hub set-anthropic-key.'
  );
}

/**
 * What the screen reader hears when an answer is no longer being written: the failure, the
 * notice that came with the answer (a refusal, a cut-off), or that the answer is complete.
 */
export function answerAnnouncement(view: ChatView): string {
  const { pending, turns } = view;
  if (pending?.error) return `The answer failed. ${pending.error}`;
  const last = turns.at(-1);
  if (pending === null && last?.role === 'assistant') return last.notice ?? 'Answer complete';
  return 'Stopped';
}
