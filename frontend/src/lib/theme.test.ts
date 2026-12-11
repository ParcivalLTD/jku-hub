import { readFileSync } from 'node:fs';
import { runInNewContext } from 'node:vm';
import { describe, expect, it } from 'vitest';
import {
  ACCENT_KEY,
  ACCENTS,
  DEFAULT_ACCENT,
  nextChoice,
  parseAccent,
  parseChoice,
  parseTransparency,
  resolveTheme,
  THEME_KEY,
  TRANSPARENCY_KEY,
} from './theme';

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

describe('accent colour', () => {
  it('reads every known accent back', () => {
    for (const accent of ACCENTS) expect(parseAccent(accent)).toBe(accent);
  });

  it('treats nothing stored or anything unknown as blue', () => {
    expect(DEFAULT_ACCENT).toBe('blue');
    expect(parseAccent(null)).toBe('blue');
    expect(parseAccent('')).toBe('blue');
    expect(parseAccent('indigo')).toBe('blue');
    expect(parseAccent('Purple')).toBe('blue');
  });
});

describe('transparency', () => {
  it('is reduced only when stored as such', () => {
    expect(parseTransparency('reduced')).toBe('reduced');
    expect(parseTransparency(null)).toBe('system');
    expect(parseTransparency('full')).toBe('system');
    expect(parseTransparency('system')).toBe('system');
  });
});

describe('static/theme.js, which runs before the app', () => {
  const script = readFileSync('static/theme.js', 'utf8');

  function run(
    stored: Record<string, string | null> | Error,
    systemDark: boolean,
  ): Record<string, string> {
    const dataset: Record<string, string> = {};
    runInNewContext(script, {
      localStorage: {
        getItem: (key: string) => {
          if (stored instanceof Error) throw stored;
          return stored[key] ?? null;
        },
      },
      window: { matchMedia: () => ({ matches: systemDark }) },
      document: { documentElement: { dataset } },
    });
    return dataset;
  }

  it.each([null, 'light', 'dark', 'purple'])('agrees with the app on the theme %j', (stored) => {
    for (const systemDark of [true, false]) {
      expect(run({ [THEME_KEY]: stored }, systemDark)['theme']).toBe(
        resolveTheme(parseChoice(stored), systemDark),
      );
    }
  });

  it.each([null, ...ACCENTS, 'indigo'])('agrees with the app on the accent %j', (stored) => {
    const accent = parseAccent(stored);
    expect(run({ [ACCENT_KEY]: stored }, false)['accent']).toBe(
      accent === DEFAULT_ACCENT ? undefined : accent,
    );
  });

  it.each([null, 'reduced', 'system', 'full'])(
    'agrees with the app on transparency %j',
    (stored) => {
      const transparency = parseTransparency(stored);
      expect(run({ [TRANSPARENCY_KEY]: stored }, false)['transparency']).toBe(
        transparency === 'system' ? undefined : transparency,
      );
    },
  );

  it('uses the defaults when storage is blocked', () => {
    expect(run(new Error('blocked'), true)).toEqual({ theme: 'dark' });
  });
});
