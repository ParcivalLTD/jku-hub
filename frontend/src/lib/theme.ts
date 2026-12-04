// Keep the storage key and the rule in sync with static/theme.js.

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
