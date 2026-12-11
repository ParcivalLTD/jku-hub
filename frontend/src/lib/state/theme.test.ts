import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ACCENT_KEY, THEME_KEY, TRANSPARENCY_KEY } from '../theme';
import { Theme } from './theme.svelte';

let items: Map<string, string>;
let dataset: Record<string, string>;
let storageListeners: ((event: StorageEvent) => void)[];

beforeEach(() => {
  items = new Map();
  dataset = {};
  storageListeners = [];
  vi.stubGlobal('localStorage', {
    getItem: (key: string) => items.get(key) ?? null,
    setItem: (key: string, value: string) => items.set(key, value),
    removeItem: (key: string) => items.delete(key),
  });
  vi.stubGlobal('document', { documentElement: { dataset } });
  vi.stubGlobal('window', {
    matchMedia: () => ({
      matches: false,
      addEventListener: () => {},
      removeEventListener: () => {},
    }),
    addEventListener: (_type: string, listener: (event: StorageEvent) => void) =>
      storageListeners.push(listener),
    removeEventListener: () => {},
  });
});

afterEach(() => {
  vi.unstubAllGlobals();
});

function fromOtherTab(key: string | null, newValue: string | null): void {
  for (const listener of storageListeners) listener({ key, newValue } as StorageEvent);
}

describe('Theme', () => {
  it('starts from what is stored and applies it to <html>', () => {
    items.set(THEME_KEY, 'dark');
    items.set(ACCENT_KEY, 'green');
    items.set(TRANSPARENCY_KEY, 'reduced');
    const theme = new Theme();
    theme.start();
    expect([theme.choice, theme.accent, theme.transparency]).toEqual(['dark', 'green', 'reduced']);
    expect(dataset).toEqual({ theme: 'dark', accent: 'green', transparency: 'reduced' });
  });

  it('sets the theme directly and keeps cycling for the sidebar', () => {
    const theme = new Theme();
    theme.start();
    theme.setChoice('dark');
    expect(items.get(THEME_KEY)).toBe('dark');
    expect(dataset['theme']).toBe('dark');
    theme.cycle();
    expect(theme.choice).toBe('system');
    expect(items.has(THEME_KEY)).toBe(false);
    expect(dataset['theme']).toBe('light');
  });

  it('stores an accent other than blue and removes it for blue', () => {
    const theme = new Theme();
    theme.start();
    theme.setAccent('pink');
    expect(items.get(ACCENT_KEY)).toBe('pink');
    expect(dataset['accent']).toBe('pink');
    theme.setAccent('blue');
    expect(items.has(ACCENT_KEY)).toBe(false);
    expect(dataset['accent']).toBeUndefined();
  });

  it('stores reduced transparency and removes it for "system"', () => {
    const theme = new Theme();
    theme.start();
    theme.setTransparency('reduced');
    expect(items.get(TRANSPARENCY_KEY)).toBe('reduced');
    expect(dataset['transparency']).toBe('reduced');
    theme.setTransparency('system');
    expect(items.has(TRANSPARENCY_KEY)).toBe(false);
    expect(dataset['transparency']).toBeUndefined();
  });

  it('follows changes made in another tab', () => {
    const theme = new Theme();
    theme.start();
    fromOtherTab(ACCENT_KEY, 'orange');
    fromOtherTab(TRANSPARENCY_KEY, 'reduced');
    fromOtherTab(THEME_KEY, 'dark');
    expect([theme.choice, theme.accent, theme.transparency]).toEqual(['dark', 'orange', 'reduced']);
    expect(dataset).toEqual({ theme: 'dark', accent: 'orange', transparency: 'reduced' });
    fromOtherTab('unrelated', 'x');
    expect(theme.accent).toBe('orange');
    // The other tab cleared the storage: everything is back to the defaults.
    fromOtherTab(null, null);
    expect([theme.choice, theme.accent, theme.transparency]).toEqual(['system', 'blue', 'system']);
    expect(dataset).toEqual({ theme: 'light' });
  });
});
