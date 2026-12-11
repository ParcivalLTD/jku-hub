import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { startSheen } from './sheen';

class FakeElement {
  values = new Map<string, string>();
  style = { setProperty: (name: string, value: string) => this.values.set(name, value) };
  constructor(private surface: FakeElement | null) {}
  closest(selector: string): FakeElement | null {
    expect(selector).toBe('.glass, .card');
    return this.surface;
  }
  getBoundingClientRect(): { left: number; top: number } {
    return { left: 100, top: 50 };
  }
}

let fine: boolean;
let listeners: ((event: PointerEvent) => void)[];
let frames: (() => void)[];

beforeEach(() => {
  fine = true;
  listeners = [];
  frames = [];
  vi.stubGlobal('Element', FakeElement);
  vi.stubGlobal('window', { matchMedia: () => ({ matches: fine }) });
  vi.stubGlobal('document', {
    addEventListener: (_type: string, listener: (event: PointerEvent) => void) =>
      listeners.push(listener),
    removeEventListener: (_type: string, listener: (event: PointerEvent) => void) => {
      listeners = listeners.filter((other) => other !== listener);
    },
  });
  vi.stubGlobal('requestAnimationFrame', (callback: () => void) => frames.push(callback));
  vi.stubGlobal('cancelAnimationFrame', () => {
    frames = [];
  });
});

afterEach(() => {
  vi.unstubAllGlobals();
});

function move(target: unknown, clientX: number, clientY: number): void {
  for (const listener of listeners) listener({ target, clientX, clientY } as PointerEvent);
}

function runFrames(): void {
  const pending = frames;
  frames = [];
  for (const frame of pending) frame();
}

describe('startSheen', () => {
  it('tells the glass under the pointer where the pointer is, once per frame', () => {
    const card = new FakeElement(null);
    const inside = new FakeElement(card);
    startSheen();
    move(inside, 130, 60);
    move(inside, 140, 75);
    expect(frames).toHaveLength(1);
    runFrames();
    expect(card.values.get('--mx')).toBe('40px');
    expect(card.values.get('--my')).toBe('25px');
  });

  it('ignores a pointer over no glass', () => {
    const plain = new FakeElement(null);
    startSheen();
    move(plain, 10, 10);
    runFrames();
    expect(plain.values.size).toBe(0);
  });

  it('does nothing without a fine pointer that hovers', () => {
    fine = false;
    startSheen();
    expect(listeners).toHaveLength(0);
  });

  it('stops listening when stopped', () => {
    const stop = startSheen();
    expect(listeners).toHaveLength(1);
    stop();
    expect(listeners).toHaveLength(0);
  });
});
