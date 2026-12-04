import { readFileSync } from 'node:fs';
import { runInNewContext } from 'node:vm';
import { describe, expect, it } from 'vitest';
import { nextChoice, parseChoice, resolveTheme, THEME_KEY } from './theme';

describe('theme choice', () => {
  it('follows the system unless the user chose', () => {
    expect(resolveTheme('system', true)).toBe('dark');
    expect(resolveTheme('system', false)).toBe('light');
    expect(resolveTheme('light', true)).toBe('light');
    expect(resolveTheme('dark', false)).toBe('dark');
  });

  it('treats anything unknown in storage as "system"', () => {
    expect(parseChoice('dark')).toBe('dark');
    expect(parseChoice('light')).toBe('light');
    expect(parseChoice(null)).toBe('system');
    expect(parseChoice('purple')).toBe('system');
  });

  it('cycles through all three', () => {
    expect(nextChoice('system')).toBe('light');
    expect(nextChoice('light')).toBe('dark');
    expect(nextChoice('dark')).toBe('system');
  });
});

describe('static/theme.js, which runs before the app', () => {
  const script = readFileSync('static/theme.js', 'utf8');

  function run(stored: string | null | Error, systemDark: boolean): string | undefined {
    const dataset: Record<string, string> = {};
    runInNewContext(script, {
      localStorage: {
        getItem: (key: string) => {
          if (stored instanceof Error) throw stored;
          return key === THEME_KEY ? stored : null;
        },
      },
      window: { matchMedia: () => ({ matches: systemDark }) },
      document: { documentElement: { dataset } },
    });
    return dataset['theme'];
  }

  it.each([null, 'light', 'dark', 'purple'])('agrees with the app for %j', (stored) => {
    for (const systemDark of [true, false]) {
      expect(run(stored, systemDark)).toBe(resolveTheme(parseChoice(stored), systemDark));
    }
  });

  it('follows the system when storage is blocked', () => {
    expect(run(new Error('blocked'), true)).toBe('dark');
  });
});
