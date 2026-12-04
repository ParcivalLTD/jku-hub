import { MINUTE } from '../time';
import {
  parsePomodoro,
  pomodoroAt,
  POMODORO_DEFAULTS,
  serializePomodoro,
  type PomodoroSettings,
  type PomodoroState,
} from '../timer';

const KEY = 'jkuhub-pomodoro';

/**
 * A pomodoro that lives only in this browser: it sends nothing and does not start or stop study
 * sessions. It survives a reload because it is computed from the moment it was started.
 */
class Pomodoro {
  settings = $state<PomodoroSettings>({ ...POMODORO_DEFAULTS });
  startedAt = $state<number | null>(null);
  /** Read out when a phase begins. */
  announcement = $state('');

  #now = $state(Date.now());
  readonly current = $derived<PomodoroState | null>(
    this.startedAt === null ? null : pomodoroAt(this.startedAt, this.settings, this.#now),
  );

  #lastPhase: string | null = null;
  #audio: AudioContext | null = null;

  start(): () => void {
    this.#read();
    this.#lastPhase = this.#phaseKey();
    const tick = (): void => {
      this.#now = Date.now();
      this.#check();
    };
    const timer = setInterval(tick, 1000);
    document.addEventListener('visibilitychange', tick);
    const onStorage = (event: StorageEvent): void => {
      if (event.key !== KEY && event.key !== null) return;
      this.#read();
      this.#lastPhase = this.#phaseKey();
    };
    window.addEventListener('storage', onStorage);
    return () => {
      clearInterval(timer);
      document.removeEventListener('visibilitychange', tick);
      window.removeEventListener('storage', onStorage);
    };
  }

  begin(): void {
    this.startedAt = Date.now();
    this.#now = this.startedAt;
    this.#lastPhase = this.#phaseKey();
    this.announcement = `Pomodoro started: ${this.settings.focus} minutes focus.`;
    if (this.settings.sound) this.#prepareSound();
    this.#save();
  }

  end(): void {
    this.startedAt = null;
    this.#lastPhase = null;
    this.announcement = 'Pomodoro stopped.';
    this.#save();
  }

  change(settings: Partial<PomodoroSettings>): void {
    this.settings = { ...this.settings, ...settings };
    // Called from the click on the checkbox, which browsers require before sound may play.
    if (settings.sound === true) {
      this.#prepareSound();
      this.#beep(1);
    }
    this.#save();
  }

  #phaseKey(): string | null {
    const current = this.current;
    return current ? `${current.round}:${current.phase}` : null;
  }

  #check(): void {
    const key = this.#phaseKey();
    if (key === this.#lastPhase) return;
    const changed = this.#lastPhase !== null && key !== null;
    this.#lastPhase = key;
    const current = this.current;
    if (!changed || !current) return;
    this.announcement =
      current.phase === 'focus'
        ? `Focus, round ${current.round}: ${this.settings.focus} minutes.`
        : `Break: ${this.settings.rest} minutes.`;
    if (this.settings.sound) this.#beep(current.phase === 'focus' ? 2 : 1);
  }

  #read(): void {
    let stored: string | null = null;
    try {
      stored = localStorage.getItem(KEY);
    } catch {
      // Storage blocked: the pomodoro then lasts until the page is closed.
    }
    const parsed = parsePomodoro(stored);
    this.settings = parsed.settings;
    // A start more than a day ago is a pomodoro that was forgotten.
    const fresh = parsed.startedAt !== null && Date.now() - parsed.startedAt < 24 * 60 * MINUTE;
    this.startedAt = fresh ? parsed.startedAt : null;
  }

  #save(): void {
    try {
      localStorage.setItem(
        KEY,
        serializePomodoro({ settings: this.settings, startedAt: this.startedAt }),
      );
    } catch {
      // See #read().
    }
  }

  #prepareSound(): void {
    try {
      this.#audio ??= new AudioContext();
      void this.#audio.resume().catch(() => {});
    } catch {
      this.#audio = null;
    }
  }

  /** Short tones made here, so that nothing is loaded. Silently nothing where sound is blocked. */
  #beep(count: number): void {
    this.#prepareSound();
    const audio = this.#audio;
    if (!audio) return;
    audio
      .resume()
      .then(() => {
        if (audio.state === 'running') this.#tones(audio, count);
      })
      .catch(() => {});
  }

  #tones(audio: AudioContext, count: number): void {
    for (let i = 0; i < count; i += 1) {
      const start = audio.currentTime + i * 0.35;
      const oscillator = audio.createOscillator();
      const gain = audio.createGain();
      oscillator.frequency.value = 880;
      gain.gain.setValueAtTime(0.0001, start);
      gain.gain.exponentialRampToValueAtTime(0.25, start + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.0001, start + 0.25);
      oscillator.connect(gain).connect(audio.destination);
      oscillator.start(start);
      oscillator.stop(start + 0.3);
    }
  }
}

export const pomodoro = new Pomodoro();
