import { describe, expect, it } from 'vitest';
import { phaseOf, formatRemaining, countdown } from './countdown';

describe('formatRemaining', () => {
  it('returns 0 s for invalid and zero ms inputs', () => {
    expect(formatRemaining(0)).toBe('0 s');
    expect(formatRemaining(-5000)).toBe('0 s');
    expect(formatRemaining(NaN)).toBe('0 s');
  });
  it('formats seconds correctly with rounding up', () => {
    expect(formatRemaining(1)).toBe('1 s');
    expect(formatRemaining(9000)).toBe('9 s');
    expect(formatRemaining(59000)).toBe('59 s');
    expect(formatRemaining(59001)).toBe('1 min 00 s');
    expect(formatRemaining(60000)).toBe('1 min 00 s');
  });
  it('formats minutes and hours correctly', () => {
    expect(formatRemaining(1450000)).toBe('24 min 10 s');
    expect(formatRemaining(3600000)).toBe('1 h 00 min');
    expect(formatRemaining(3900000)).toBe('1 h 05 min');
    expect(formatRemaining(5400000)).toBe('1 h 30 min');
  });
  it('formats days correctly', () => {
    expect(formatRemaining(25 * 3600000)).toBe('1 d 1 h');
    expect(formatRemaining(2 * 86400000)).toBe('2 d');
    expect(formatRemaining(2 * 86400000 + 3 * 3600000)).toBe('2 d 3 h');
  });
});

describe('phaseOf', () => {
  const start = '2026-11-27T09:00:00Z';
  const end = '2026-11-27T10:30:00Z';
  it('returns upcoming before start time', () => {
    expect(phaseOf(start, end, '2026-11-27T08:00:00Z')).toBe('upcoming');
  });
  it('returns running at and between start/end times', () => {
    expect(phaseOf(start, end, start)).toBe('running');
    expect(phaseOf(start, end, '2026-11-27T10:00:00Z')).toBe('running');
  });
  it('returns over at and after end time', () => {
    expect(phaseOf(start, end, end)).toBe('over');
    expect(phaseOf(start, end, '2026-11-27T11:00:00Z')).toBe('over');
  });
  it('never calls an event without duration running', () => {
    expect(phaseOf(start, start, start)).toBe('over');
    expect(phaseOf(start, start, '2026-11-27T08:59:59Z')).toBe('upcoming');
  });
  it('accepts numeric epoch ms instants', () => {
    expect(phaseOf(0, 1000, 500)).toBe('running');
  });
});

describe('countdown', () => {
  const start = '2026-11-27T09:00:00Z';
  const end = '2026-11-27T10:30:00Z';
  it('displays starts in with correct duration', () => {
    expect(countdown(start, end, '2026-11-27T08:00:00Z')).toEqual({
      phase: 'upcoming',
      label: 'Starts in',
      value: '1 h 00 min',
    });
  });
  it('displays ends in with correct duration', () => {
    expect(countdown(start, end, '2026-11-27T09:50:00Z')).toEqual({
      phase: 'running',
      label: 'Ends in',
      value: '40 min 00 s',
    });
  });
  it('displays ended with empty value', () => {
    expect(countdown(start, end, end)).toEqual({
      phase: 'over',
      label: 'Ended',
      value: '',
    });
  });
});
