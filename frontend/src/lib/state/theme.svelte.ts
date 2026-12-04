import { nextChoice, parseChoice, resolveTheme, THEME_KEY, type ThemeChoice } from '../theme';

class Theme {
  choice = $state<ThemeChoice>('system');

  start(): () => void {
    try {
      this.choice = parseChoice(localStorage.getItem(THEME_KEY));
    } catch {
      // Storage blocked: the choice then lasts until the page is closed.
    }
    this.#apply();
    const media = window.matchMedia('(prefers-color-scheme: dark)');
    const onSystemChange = (): void => this.#apply();
    const onStorage = (event: StorageEvent): void => {
      if (event.key !== THEME_KEY && event.key !== null) return;
      this.choice = parseChoice(event.newValue);
      this.#apply();
    };
    media.addEventListener('change', onSystemChange);
    window.addEventListener('storage', onStorage);
    return () => {
      media.removeEventListener('change', onSystemChange);
      window.removeEventListener('storage', onStorage);
    };
  }

  cycle(): void {
    this.choice = nextChoice(this.choice);
    try {
      if (this.choice === 'system') localStorage.removeItem(THEME_KEY);
      else localStorage.setItem(THEME_KEY, this.choice);
    } catch {
      // See start().
    }
    this.#apply();
  }

  #apply(): void {
    const dark = window.matchMedia('(prefers-color-scheme: dark)').matches;
    document.documentElement.dataset['theme'] = resolveTheme(this.choice, dark);
  }
}

export const theme = new Theme();
