import { DAY, HOUR, MINUTE, toMs, type Instant } from './time';

export type Phase = 'upcoming' | 'running' | 'over';

export function phaseOf(start: Instant, end: Instant, now: Instant): Phase {
  const t = toMs(now);
  if (t < toMs(start)) return 'upcoming';
  return t < toMs(end) ? 'running' : 'over';
}

/**
 * Time left, coarser the further away it is:
 * "2 d 3 h", "1 h 05 min", "24 min 10 s", "9 s".
 */
export function formatRemaining(ms: number): string {
  if (!Number.isFinite(ms) || ms <= 0) return '0 s';
  // Round up so that "0 s" only appears once the moment has actually come.
  const seconds = Math.ceil(ms / 1000);
  const pad = (n: number): string => String(n).padStart(2, '0');
  const days = Math.floor(seconds / (DAY / 1000));
  const hours = Math.floor(seconds / (HOUR / 1000)) % 24;
  const minutes = Math.floor(seconds / (MINUTE / 1000)) % 60;
  const rest = seconds % 60;
  if (days > 0) return hours ? `${days} d ${hours} h` : `${days} d`;
  if (hours > 0) return `${hours} h ${pad(minutes)} min`;
  if (minutes > 0) return `${minutes} min ${pad(rest)} s`;
  return `${rest} s`;
}

export interface Countdown {
  phase: Phase;
  /** "Starts in", "Ends in" or "Ended" */
  label: string;
  /** Empty once the event is over. */
  value: string;
}

export function countdown(start: Instant, end: Instant, now: Instant): Countdown {
  const phase = phaseOf(start, end, now);
  const t = toMs(now);
  switch (phase) {
    case 'upcoming':
      return { phase, label: 'Starts in', value: formatRemaining(toMs(start) - t) };
    case 'running':
      return { phase, label: 'Ends in', value: formatRemaining(toMs(end) - t) };
    case 'over':
      return { phase, label: 'Ended', value: '' };
  }
}
