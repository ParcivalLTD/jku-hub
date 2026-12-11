// Keep the storage keys, the defaults and the rules in sync with static/theme.js.

export type ThemeChoice = 'system' | 'light' | 'dark';

export const THEME_KEY = 'jkuhub-theme';

export function parseChoice(stored: string | null): ThemeChoice {
  return stored === 'light' || stored === 'dark' ? stored : 'system';
}

export function resolveTheme(choice: ThemeChoice, systemDark: boolean): 'light' | 'dark' {
  if (choice === 'system') return systemDark ? 'dark' : 'light';
  return choice;
}

export function nextChoice(choice: ThemeChoice): ThemeChoice {
  if (choice === 'system') return 'light';
  return choice === 'light' ? 'dark' : 'system';
}

// -- accent colour ----------------------------------------------------------------------------

export const ACCENTS = ['blue', 'purple', 'pink', 'orange', 'green', 'graphite'] as const;

export type AccentKey = (typeof ACCENTS)[number];

export const ACCENT_KEY = 'jkuhub-accent';

/** Blue is the default: it is never stored and needs no data-accent attribute. */
export const DEFAULT_ACCENT: AccentKey = 'blue';

export function parseAccent(stored: string | null): AccentKey {
  return ACCENTS.find((accent) => accent === stored) ?? DEFAULT_ACCENT;
}

// -- transparency -----------------------------------------------------------------------------

/** "system" follows prefers-reduced-transparency; "reduced" always uses solid surfaces. */
export type TransparencyChoice = 'system' | 'reduced';

export const TRANSPARENCY_KEY = 'jkuhub-transparency';

export function parseTransparency(stored: string | null): TransparencyChoice {
  return stored === 'reduced' ? 'reduced' : 'system';
}
