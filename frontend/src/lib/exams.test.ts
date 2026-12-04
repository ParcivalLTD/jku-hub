import { describe, expect, it } from 'vitest';
import type { Exam } from './api/types';
import {
  examMeta,
  examTime,
  pastExams,
  registrationOf,
  registrationWindow,
  seatsOf,
  splitExams,
  unregisterNote,
} from './exams';

const TODAY = '2030-11-27';
const NOW = '2030-11-27T10:00:00+01:00';

const BASE: Exam = {
  id: 1,
  title: 'Exam',
  lva_nr: '999.001',
  term: '2030W',
  course_key: null,
  course_type: 'VL',
  start: '2030-12-10T09:00:00+01:00',
  end: '2030-12-10T11:00:00+01:00',
  location: null,
  room: null,
  mode: null,
  registered: false,
  registration_state: null,
  registration_begin: '2030-11-20T00:00:00+01:00',
  registration_end: '2030-12-05T23:59:00+01:00',
  unregister_deadline: null,
  registrations: null,
  max_registrations: null,
  status: 'scheduled',
  change: null,
};

const exam = (extra: Partial<Exam> = {}): Exam => ({ ...BASE, ...extra });

describe('registrationOf', () => {
  it('says yes and no', () => {
    expect(registrationOf(exam({ registered: true, registration_state: 'SIGNON' }))).toEqual({
      level: 'yes',
      text: 'Registered',
    });
    expect(registrationOf(exam({ registered: false }))).toEqual({
      level: 'no',
      text: 'Not registered',
    });
  });

  it('never turns an unknown state into a yes or a no', () => {
    expect(registrationOf(exam({ registered: null, registration_state: 'WAITLIST' }))).toEqual({
      level: 'unknown',
      text: 'Registration state unknown (WAITLIST)',
    });
  });

  it.each([null, '', '  '])('is unknown without a raw value (%j)', (registration_state) => {
    expect(registrationOf(exam({ registered: null, registration_state })).text).toBe(
      'Registration state unknown',
    );
  });

  it('treats a missing value as unknown, too', () => {
    const odd = { registered: undefined, registration_state: null } as unknown as Exam;
    expect(registrationOf(odd).level).toBe('unknown');
  });
});

describe('registrationWindow', () => {
  const windowOf = (extra: Partial<Exam>, now = NOW) => registrationWindow(exam(extra), now, TODAY);

  it('is open between begin and end', () => {
    expect(windowOf({})).toEqual({
      phase: 'open',
      text: 'Registration open until Thu 5 Dec, 23:59',
      urgent: false,
    });
  });

  it('names both ends before it opens', () => {
    expect(windowOf({ registration_begin: '2030-12-01T00:00:00+01:00' })).toEqual({
      phase: 'before',
      text: 'Registration from Sun 1 Dec, 00:00 to Thu 5 Dec, 23:59',
      urgent: false,
    });
  });

  it('is open from the very first to the very last moment', () => {
    const begin = '2030-11-27T10:00:00+01:00';
    const end = '2030-11-27T12:00:00+01:00';
    const at = (now: string) =>
      windowOf({ registration_begin: begin, registration_end: end }, now).phase;
    expect(at('2030-11-27T09:59:59+01:00')).toBe('before');
    expect(at(begin)).toBe('open');
    expect(at(end)).toBe('open');
    expect(at('2030-11-27T12:00:01+01:00')).toBe('closed');
  });

  it('is urgent in its last two days unless registered', () => {
    const end = { registration_end: '2030-11-29T09:00:00+01:00' };
    expect(windowOf(end).urgent).toBe(true);
    expect(windowOf({ ...end, registered: null }).urgent).toBe(true);
    expect(windowOf({ ...end, registered: true }).urgent).toBe(false);
    expect(windowOf({ registration_end: '2030-11-29T10:00:01+01:00' }).urgent).toBe(false);
  });

  it('closes, whatever the begin says', () => {
    const closed = windowOf({
      registration_begin: null,
      registration_end: '2030-11-26T12:00:00+01:00',
    });
    expect(closed.phase).toBe('closed');
    expect(closed.text).toBe('Registration closed on Tue 26 Nov, 12:00');
    expect(closed.urgent).toBe(false);
  });

  it('does not claim to be open when the begin is not known', () => {
    const window = windowOf({ registration_begin: null });
    expect(window.phase).toBe('unknown');
    expect(window.text).toBe('Registration ends on Thu 5 Dec, 23:59');
  });

  it('copes without an end and without anything', () => {
    expect(windowOf({ registration_end: null }).text).toBe(
      'Registration open since Wed 20 Nov, 00:00, end not known',
    );
    expect(
      windowOf({ registration_begin: '2030-12-01T00:00:00+01:00', registration_end: null }).text,
    ).toBe('Registration opens on Sun 1 Dec, 00:00');
    expect(windowOf({ registration_begin: null, registration_end: null }).text).toBe(
      'Registration window not known',
    );
  });

  it('keeps a plain end date open until the end of that day', () => {
    const end = { registration_end: '2030-11-27' };
    expect(windowOf(end, '2030-11-27T23:59:00+01:00').phase).toBe('open');
    expect(windowOf(end, '2030-11-28T00:00:00+01:00').phase).toBe('closed');
  });
});

describe('unregisterNote', () => {
  const note = (extra: Partial<Exam>) => unregisterNote(exam(extra), NOW, TODAY);

  it('names the deadline before and after', () => {
    expect(note({ unregister_deadline: '2030-12-06T12:00:00+01:00' })).toBe(
      'Unregister until Fri 6 Dec, 12:00',
    );
    expect(note({ unregister_deadline: '2030-11-26T12:00:00+01:00' })).toBe(
      'Unregistering was possible until Tue 26 Nov, 12:00',
    );
  });

  it('only mentions a missing deadline to somebody who is registered', () => {
    expect(note({ registered: true })).toBe('Unregister deadline not known');
    expect(note({ registered: false })).toBeNull();
    expect(note({ registered: null })).toBeNull();
  });
});

describe('seatsOf', () => {
  it.each([
    [34, 120, '34 of 120 seats taken', false],
    [120, 120, '120 of 120 seats taken (full)', true],
    [121, 120, '121 of 120 seats taken (full)', true],
    [0, 0, '0 of 0 seats taken', false],
    [34, null, '34 registered, limit not known', false],
    [null, 120, '120 seats', false],
    [null, null, 'Seats not known', false],
  ])('%j of %j reads %s', (registrations, max_registrations, text, full) => {
    expect(seatsOf({ registrations, max_registrations })).toEqual({ text, full });
  });
});

describe('examTime and examMeta', () => {
  it('copes without an end', () => {
    expect(examTime(exam(), TODAY)).toBe('Tue 10 Dec, 09:00–11:00');
    expect(examTime(exam({ end: null }), TODAY)).toBe('Tue 10 Dec, 09:00');
  });

  it('lists what is known', () => {
    expect(examMeta(exam({ mode: 'written' }))).toBe('VL · LVA 999.001 · 2030W · written');
    expect(examMeta(exam({ course_type: null, lva_nr: null, term: null }))).toBe('');
  });
});

describe('pastExams', () => {
  const past = exam({
    id: 2,
    start: '2030-10-01T09:00:00+02:00',
    end: '2030-10-01T10:00:00+02:00',
  });
  const older = exam({ id: 3, start: '2030-06-01T09:00:00+02:00', end: null });
  const running = exam({
    id: 4,
    start: '2030-11-27T09:00:00+01:00',
    end: '2030-11-27T11:00:00+01:00',
  });

  it('keeps what is over, latest first', () => {
    expect(pastExams([older, exam(), past], [], NOW).map((e) => e.id)).toEqual([2, 3]);
  });

  it('splits a course page: coming and running soonest first, then past ones', () => {
    const { upcoming, past: over } = splitExams([older, exam(), past, running], NOW);
    expect(upcoming.map((e) => e.id)).toEqual([4, 1]);
    expect(over.map((e) => e.id)).toEqual([2, 3]);
  });

  it('never lists an exam twice and leaves running ones alone', () => {
    expect(pastExams([older, past, running], [older], NOW).map((e) => e.id)).toEqual([2]);
  });
});
