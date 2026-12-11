import {
  ACCENT_KEY,
  DEFAULT_ACCENT,
  nextChoice,
  parseAccent,
  parseChoice,
  parseTransparency,
  resolveTheme,
  THEME_KEY,
  TRANSPARENCY_KEY,
  type AccentKey,
  type ThemeChoice,
  type TransparencyChoice,
} from '../theme';

/** Null removes the item: defaults are never stored. */
function store(key: string, value: string | null): void {
  try {
    if (value === null) localStorage.removeItem(key);
    else localStorage.setItem(key, value);
  } catch {
    // Storage blocked: the choice then lasts until the page is closed.
  }
}

function read(key: string): string | null {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

/** Theme, accent colour and transparency: chosen here, applied as data attributes on <html>. */
export class Theme {
  choice = $state<ThemeChoice>('system');
  accent = $state<AccentKey>(DEFAULT_ACCENT);
  transparency = $state<TransparencyChoice>('system');

  start(): () => void {
    this.choice = parseChoice(read(THEME_KEY));
    this.accent = parseAccent(read(ACCENT_KEY));
    this.transparency = parseTransparency(read(TRANSPARENCY_KEY));
    this.#apply();
    const media = window.matchMedia('(prefers-color-scheme: dark)');
    const onSystemChange = (): void => this.#apply();
    // Another tab changed a choice (key null: that tab cleared the storage).
    const onStorage = (event: StorageEvent): void => {
      const all = event.key === null;
      if (all || event.key === THEME_KEY) this.choice = parseChoice(event.newValue);
      if (all || event.key === ACCENT_KEY) this.accent = parseAccent(event.newValue);
      if (all || event.key === TRANSPARENCY_KEY) {
        this.transparency = parseTransparency(event.newValue);
      }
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
    this.setChoice(nextChoice(this.choice));
  }

  setChoice(choice: ThemeChoice): void {
    this.choice = choice;
    store(THEME_KEY, choice === 'system' ? null : choice);
    this.#apply();
  }

  setAccent(accent: AccentKey): void {
    this.accent = accent;
    store(ACCENT_KEY, accent === DEFAULT_ACCENT ? null : accent);
    this.#apply();
  }

  setTransparency(transparency: TransparencyChoice): void {
    this.transparency = transparency;
    store(TRANSPARENCY_KEY, transparency === 'system' ? null : transparency);
    this.#apply();
  }

  #apply(): void {
    const dark = window.matchMedia('(prefers-color-scheme: dark)').matches;
    const dataset = document.documentElement.dataset;
    dataset['theme'] = resolveTheme(this.choice, dark);
    if (this.accent === DEFAULT_ACCENT) delete dataset['accent'];
    else dataset['accent'] = this.accent;
    if (this.transparency === 'system') delete dataset['transparency'];
    else dataset['transparency'] = this.transparency;
  }
}

export const theme = new Theme();
