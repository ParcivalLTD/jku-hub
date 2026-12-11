import { describe, expect, it } from 'vitest';
import {
  CHORD_MS,
  IDLE,
  isTyping,
  SHORTCUTS,
  step,
  type KeyInput,
  type ShortcutAction,
} from './shortcuts';

function key(name: string, extra: Partial<KeyInput> = {}): KeyInput {
  return {
    key: name,
    ctrlKey: false,
    metaKey: false,
    altKey: false,
    typing: false,
    time: 0,
    ...extra,
  };
}

/** The action of the last key in a sequence. */
function press(...keys: KeyInput[]): ShortcutAction | null {
  let state = IDLE;
  let last: ShortcutAction | null = null;
  for (const input of keys) {
    const result = step(state, input);
    state = result.state;
    last = result.action;
  }
  return last;
}

describe('step', () => {
  it.each([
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
  ])('g %s goes to %s', (second, action) => {
    expect(press(key('g'), key(second, { time: 100 }))).toBe(action);
  });

  it('does nothing for the second key alone or for another one', () => {
    expect(press(key('t'))).toBeNull();
    expect(press(key('g'), key('x'))).toBeNull();
  });

  it('needs both keys in a row', () => {
    expect(press(key('g'), key('x'), key('t'))).toBeNull();
  });

  it('waits only so long for the second key', () => {
    expect(press(key('g'), key('t', { time: CHORD_MS }))).toBe('today');
    expect(press(key('g'), key('t', { time: CHORD_MS + 1 }))).toBeNull();
  });

  it('starts again with another g once the first one has run out', () => {
    const late = CHORD_MS + 1;
    expect(press(key('g'), key('g', { time: late }))).toBeNull();
    expect(press(key('g'), key('g', { time: late }), key('w', { time: late + 500 }))).toBe('week');
  });

  it('is done after g g', () => {
    expect(press(key('g'), key('g', { time: 100 }), key('w', { time: 200 }))).toBeNull();
  });

  it('opens the search with /, which is Shift+7 on a German keyboard', () => {
    expect(press(key('/'))).toBe('search');
    expect(press(key('Shift'), key('/'))).toBe('search');
    expect(press(key('/', { typing: true }))).toBeNull();
    expect(press(key('/', { ctrlKey: true }))).toBeNull();
  });

  it('lists every shortcut in the help', () => {
    const listed = SHORTCUTS.map((shortcut) => shortcut.keys.join(' '));
    const all = [
      'g a',
      'g t',
      'g w',
      'g d',
      'g e',
      'g g',
      'g c',
      'g n',
      'g p',
      'g m',
      'g r',
      'g s',
      'g ,',
    ];
    for (const keys of [...all, '/', '?']) {
      expect(listed).toContain(keys);
    }
  });

  it('opens the help with ?, also right after Shift', () => {
    expect(press(key('?'))).toBe('help');
    expect(press(key('Shift'), key('?'))).toBe('help');
  });

  it('ignores everything while typing', () => {
    expect(press(key('?', { typing: true }))).toBeNull();
    expect(press(key('g', { typing: true }), key('t'))).toBeNull();
    expect(press(key('g'), key('t', { typing: true }))).toBeNull();
  });

  it.each(['ctrlKey', 'metaKey', 'altKey'] as const)('leaves %s combinations alone', (modifier) => {
    expect(press(key('g'), key('t', { [modifier]: true }))).toBeNull();
    expect(press(key('?', { [modifier]: true }))).toBeNull();
  });
});

describe('isTyping', () => {
  it.each([
    [{ tagName: 'INPUT', type: 'text' }],
    [{ tagName: 'INPUT', type: 'search' }],
    [{ tagName: 'INPUT', type: 'password' }],
    [{ tagName: 'INPUT' }],
    [{ tagName: 'TEXTAREA' }],
    [{ tagName: 'SELECT' }],
    [{ tagName: 'DIV', isContentEditable: true }],
  ])('is true for %j', (target) => {
    expect(isTyping(target)).toBe(true);
  });

  it.each([
    [{ tagName: 'INPUT', type: 'checkbox' }],
    [{ tagName: 'BUTTON' }],
    [{ tagName: 'BODY' }],
    [{}],
  ])('is false for %j', (target) => {
    expect(isTyping(target)).toBe(false);
  });
});
