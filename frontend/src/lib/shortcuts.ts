export type GoTarget =
  | 'ask'
  | 'today'
  | 'week'
  | 'deadlines'
  | 'exams'
  | 'grades'
  | 'courses'
  | 'news'
  | 'planner'
  | 'mensa'
  | 'rooms'
  | 'timer'
  | 'settings';
export type ShortcutAction = GoTarget | 'search' | 'help';

export const SHORTCUTS: readonly { keys: readonly string[]; label: string }[] = [
  { keys: ['g', 'a'], label: 'Go to Ask' },
  { keys: ['g', 't'], label: 'Go to Today' },
  { keys: ['g', 'w'], label: 'Go to Week' },
  { keys: ['g', 'd'], label: 'Go to Deadlines' },
  { keys: ['g', 'e'], label: 'Go to Exams' },
  { keys: ['g', 'g'], label: 'Go to Grades' },
  { keys: ['g', 'c'], label: 'Go to Courses' },
  { keys: ['g', 'n'], label: 'Go to News' },
  { keys: ['g', 'p'], label: 'Go to Planner' },
  { keys: ['g', 'm'], label: 'Go to Mensa' },
  { keys: ['g', 'r'], label: 'Go to Rooms' },
  { keys: ['g', 's'], label: 'Go to Study timer' },
  { keys: ['g', ','], label: 'Go to Settings' },
  { keys: ['/'], label: 'Search' },
  { keys: ['?'], label: 'Show this help' },
  { keys: ['Esc'], label: 'Close a dialog or the search results' },
];

const GO_TARGETS = new Map<string, GoTarget>([
  ['a', 'ask'],
  ['t', 'today'],
  ['w', 'week'],
  ['d', 'deadlines'],
  ['e', 'exams'],
  ['g', 'grades'],
  ['c', 'courses'],
  ['n', 'news'],
  ['p', 'planner'],
  ['m', 'mensa'],
  ['r', 'rooms'],
  ['s', 'timer'],
  [',', 'settings'],
]);

/** How long "g" waits for its second key. */
export const CHORD_MS = 1500;

export interface KeyInput {
  key: string;
  ctrlKey: boolean;
  metaKey: boolean;
  altKey: boolean;
  typing: boolean;
  time: number;
}

export interface ChordState {
  /** When "g" was pressed, or null. */
  since: number | null;
}

export const IDLE: ChordState = { since: null };

export function step(
  state: ChordState,
  input: KeyInput,
): { state: ChordState; action: ShortcutAction | null } {
  if (input.typing || input.ctrlKey || input.metaKey || input.altKey) {
    return { state: IDLE, action: null };
  }
  // Holding Shift to type "?" also sends a key event of its own.
  if (input.key === 'Shift') return { state, action: null };
  if (input.key === '?') return { state: IDLE, action: 'help' };
  if (input.key === '/') return { state: IDLE, action: 'search' };

  const key = input.key.toLowerCase();
  if (state.since !== null && input.time - state.since <= CHORD_MS) {
    const action = GO_TARGETS.get(key);
    if (action) return { state: IDLE, action };
  }
  return { state: key === 'g' ? { since: input.time } : IDLE, action: null };
}

const NON_TEXT_INPUTS = new Set(['checkbox', 'radio', 'button', 'submit', 'reset']);

/** Is the user typing into this element? */
export function isTyping(target: {
  tagName?: string;
  type?: string;
  isContentEditable?: boolean;
}): boolean {
  if (target.isContentEditable) return true;
  const tag = target.tagName?.toLowerCase();
  if (tag === 'textarea' || tag === 'select') return true;
  return tag === 'input' && !NON_TEXT_INPUTS.has(target.type ?? 'text');
}
