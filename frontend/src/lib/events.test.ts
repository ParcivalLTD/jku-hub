import { describe, expect, it } from 'vitest';
import type { Change, ChangeItemType, ChangeKind, EventStatus, HubEvent, Room } from './api/types';
import {
  changeLabel,
  eventMeta,
  eventSummary,
  nowAndNext,
  oldAndNew,
  oldTimeAndRoom,
  otherRoomName,
  roomName,
  STATUS_LABEL,
  statusLabel,
} from './events';

// Vienna is UTC+1 in late November: 09:00Z is 10:00 on Friday 27 Nov.
const NOW = '2026-11-27T09:00:00Z';

const BASE_EVENT: HubEvent = {
  id: 1,
  kind: 'course',
  title: 'Seminar Testing',
  lva_nr: '999.001',
  course_type: null,
  lecturer: null,
  start: '2026-11-27T09:15:00Z',
  end: '2026-11-27T10:45:00Z',
  location: null,
  room: null,
  status: 'scheduled',
  change: null,
  source: 'test',
  course_key: null,
};

function makeEvent(overrides: Partial<HubEvent> = {}): HubEvent {
  return { ...BASE_EVENT, ...overrides };
}

const BASE_CHANGE: Change = {
  id: 7,
  kind: 'moved',
  item_type: 'event',
  item_id: 1,
  title: 'Seminar Testing',
  detected_at: '2026-11-26T08:00:00Z',
  old: null,
  new: null,
};

function makeChange(overrides: Partial<Change>): Change {
  return { ...BASE_CHANGE, ...overrides };
}

// A lecture hall as the backend sends it: KUSSS's name, the room number, and the hall as alias.
const HS18: Room = {
  raw: 'HS 18',
  code: 'ZZ 123A',
  building_prefix: 'ZZ',
  building_name: 'Testgebäude',
  map_url: null,
  alias: 'HS 18',
};

describe('STATUS_LABEL and statusLabel', () => {
  it('labels each status', () => {
    expect(STATUS_LABEL.scheduled).toBe('');
    expect(STATUS_LABEL.cancelled).toBe('Cancelled or removed');
    expect(STATUS_LABEL.moved).toBe('Moved');
    expect(STATUS_LABEL.room_changed).toBe('Room changed');
    expect(STATUS_LABEL.new).toBe('New');
  });

  it('returns an empty label for an unknown status', () => {
    const status = 'nonsense' as EventStatus;
    expect(statusLabel(makeEvent({ status }))).toBe('');
  });

  it('says that a restored event is back, which the API reports as new', () => {
    const change = makeChange({ kind: 'restored' });
    expect(statusLabel(makeEvent({ status: 'new', change }))).toBe('Back in KUSSS');
    expect(statusLabel(makeEvent({ status: 'new' }))).toBe('New');
  });
});

describe('changeLabel', () => {
  it('says what kind of thing is new', () => {
    expect(changeLabel('added', 'event')).toBe('New in the timetable');
    expect(changeLabel('added', 'deadline')).toBe('New deadline');
    expect(changeLabel('added', 'grade')).toBe('New grade');
    expect(changeLabel('added', 'exam')).toBe('New exam');
    expect(changeLabel('added', 'activity')).toBe('New in Moodle');
  });

  it('never claims that a missing event or exam was cancelled for certain', () => {
    expect(changeLabel('removed', 'deadline')).toBe('Deadline removed');
    expect(changeLabel('removed', 'event')).toBe('Cancelled or removed');
    expect(changeLabel('removed', 'exam')).toBe('Exam cancelled or removed');
  });

  it('words an update by the kind of thing', () => {
    expect(changeLabel('updated', 'event')).toBe('Details changed');
    expect(changeLabel('updated', 'grade')).toBe('Grade changed');
    expect(changeLabel('updated', 'activity')).toBe('Changed in Moodle');
  });

  it('is never empty, whatever the combination', () => {
    const kinds: ChangeKind[] = [
      'added',
      'removed',
      'moved',
      'room_changed',
      'restored',
      'updated',
    ];
    const types: ChangeItemType[] = ['event', 'deadline', 'grade', 'exam', 'activity'];
    for (const kind of kinds) {
      for (const type of types) expect(changeLabel(kind, type)).not.toBe('');
    }
  });

  it('words a moved item differently for deadlines and events', () => {
    expect(changeLabel('moved', 'deadline')).toBe('Due date changed');
    expect(changeLabel('moved', 'event')).toBe('Moved');
  });

  it('words a room change', () => {
    expect(changeLabel('room_changed', 'event')).toBe('Room changed');
  });

  it('words a restored item differently for deadlines and events', () => {
    expect(changeLabel('restored', 'deadline')).toBe('Deadline is back');
    expect(changeLabel('restored', 'event')).toBe('Back in KUSSS');
  });

  it('falls back to Changed for an unknown kind or type', () => {
    expect(changeLabel('unknown' as ChangeKind, 'event')).toBe('Changed');
    expect(changeLabel('added', 'unknown' as ChangeItemType)).toBe('Changed');
    expect(changeLabel('constructor' as ChangeKind, 'event')).toBe('Changed');
    expect(changeLabel('added', '__proto__' as ChangeItemType)).toBe('Changed');
  });
});

describe('roomName', () => {
  it('is the name KUSSS uses', () => {
    expect(roomName(makeEvent({ room: HS18, location: 'HS 18' }))).toBe('HS 18');
  });

  it('falls back to the location when there is no room', () => {
    expect(roomName(makeEvent({ location: 'Audimax' }))).toBe('Audimax');
  });

  it('returns null when neither room nor location is known', () => {
    expect(roomName(makeEvent())).toBeNull();
  });
});

describe('otherRoomName', () => {
  it('adds the room number of a lecture hall', () => {
    expect(otherRoomName(makeEvent({ room: HS18 }))).toBe('ZZ 123A');
  });

  it('does not repeat the same name in another spelling', () => {
    const room: Room = { ...HS18, raw: 'zz  123a', alias: null };
    expect(otherRoomName(makeEvent({ room }))).toBeNull();
  });

  it('is empty without a resolved room', () => {
    expect(otherRoomName(makeEvent({ location: 'Audimax' }))).toBeNull();
    expect(otherRoomName(makeEvent({ room: { ...HS18, code: null, alias: null } }))).toBeNull();
  });
});

describe('oldAndNew', () => {
  it('shows a same-day time move as two time ranges', () => {
    const change = makeChange({
      kind: 'moved',
      item_type: 'event',
      old: { start: '2026-11-27T08:00:00Z', end: '2026-11-27T09:30:00Z' },
      new: { start: '2026-11-27T10:00:00Z', end: '2026-11-27T11:30:00Z' },
    });
    expect(oldAndNew(change, NOW)).toEqual([
      { what: 'Time', from: '09:00–10:30', to: '11:00–12:30' },
    ]);
  });

  it('adds the day names when a move crosses to another day', () => {
    const change = makeChange({
      kind: 'moved',
      item_type: 'event',
      old: { start: '2026-11-27T08:00:00Z', end: '2026-11-27T09:30:00Z' },
      new: { start: '2026-11-28T08:00:00Z', end: '2026-11-28T09:30:00Z' },
    });
    expect(oldAndNew(change, NOW)).toEqual([
      {
        what: 'Time',
        from: 'Fri 27 Nov, 09:00–10:30',
        to: 'Sat 28 Nov, 09:00–10:30',
      },
    ]);
  });

  it('shows a room change', () => {
    const change = makeChange({
      kind: 'room_changed',
      item_type: 'event',
      old: { location: 'HS 1' },
      new: { location: 'HS 18' },
    });
    expect(oldAndNew(change, NOW)).toEqual([{ what: 'Room', from: 'HS 1', to: 'HS 18' }]);
  });

  it('names a missing room on either side of a room change', () => {
    const change = makeChange({
      kind: 'room_changed',
      old: { location: null },
      new: { location: 'HS 18' },
    });
    expect(oldAndNew(change, NOW)).toEqual([{ what: 'Room', from: 'no room given', to: 'HS 18' }]);
  });

  it('leaves out what stayed the same in a move', () => {
    const change = makeChange({
      old: { start: '2026-11-27T08:00:00Z', end: '2026-11-27T09:30:00Z', location: 'HS 18' },
      new: { start: '2026-11-27T10:00:00Z', end: '2026-11-27T11:30:00Z', location: 'HS 18' },
    });
    expect(oldAndNew(change, NOW).map((row) => row.what)).toEqual(['Time']);
  });

  it('shows a removed time with no new value', () => {
    const change = makeChange({
      kind: 'removed',
      item_type: 'event',
      old: { start: '2026-11-27T08:00:00Z', end: '2026-11-27T09:30:00Z' },
      new: null,
    });
    expect(oldAndNew(change, NOW)).toEqual([
      { what: 'Time', from: 'Fri 27 Nov, 09:00–10:30', to: null },
    ]);
  });

  it('shows an added room with no old value', () => {
    const change = makeChange({
      kind: 'added',
      item_type: 'event',
      old: null,
      new: { location: 'HS 18' },
    });
    expect(oldAndNew(change, NOW)).toEqual([{ what: 'Room', from: null, to: 'HS 18' }]);
  });

  it('shows a deadline due date change in Vienna time', () => {
    const change = makeChange({
      kind: 'moved',
      item_type: 'deadline',
      old: { due: '2026-12-04T10:00:00Z' },
      new: { due: '2026-12-08T10:00:00Z' },
    });
    expect(oldAndNew(change, NOW)).toEqual([
      { what: 'Due', from: 'Fri 4 Dec, 11:00', to: 'Tue 8 Dec, 11:00' },
    ]);
  });

  it('returns no rows when there is nothing on either side', () => {
    expect(oldAndNew(makeChange({ old: null, new: null }), NOW)).toEqual([]);
  });
});

describe('oldTimeAndRoom', () => {
  const change = makeChange({
    old: { start: '2026-11-27T08:00:00Z', end: '2026-11-27T09:30:00Z', location: 'HS 1' },
    new: { start: '2026-11-27T10:00:00Z', end: '2026-11-27T11:30:00Z', location: 'HS 18' },
  });

  it('gives the old values of a moved event', () => {
    expect(oldTimeAndRoom(makeEvent({ status: 'moved', change }), NOW)).toEqual({
      time: '09:00–10:30',
      room: 'HS 1',
    });
  });

  it('gives nothing when the event is not marked as changed', () => {
    const none = { time: null, room: null };
    expect(oldTimeAndRoom(makeEvent({ status: 'scheduled', change }), NOW)).toEqual(none);
    expect(oldTimeAndRoom(makeEvent({ status: 'moved' }), NOW)).toEqual(none);
  });
});

describe('nowAndNext', () => {
  const at = (id: number, start: string, end: string, extra: Partial<HubEvent> = {}): HubEvent =>
    makeEvent({ id, start: `2026-11-27T${start}:00Z`, end: `2026-11-27T${end}:00Z`, ...extra });
  const running = at(1, '08:30', '09:30');
  const later = at(2, '12:00', '13:00');

  it('finds the running class and the next one', () => {
    expect(nowAndNext([running, later], later, NOW)).toEqual({ running: [running], next: later });
  });

  it('shows all classes that run at the same time', () => {
    const second = at(3, '08:45', '10:00');
    expect(nowAndNext([running, second], null, NOW)).toEqual({
      running: [running, second],
      next: null,
    });
  });

  it('never offers a cancelled class', () => {
    const cancelledNow = at(4, '08:30', '09:30', { status: 'cancelled' });
    const cancelledNext = at(5, '10:00', '11:00', { status: 'cancelled' });
    expect(nowAndNext([cancelledNow, cancelledNext, later], later, NOW)).toEqual({
      running: [],
      next: later,
    });
  });

  it('moves on when the next event has begun since the API answered', () => {
    const begun = at(6, '08:55', '10:00');
    expect(nowAndNext([begun, later], begun, NOW)).toEqual({ running: [begun], next: later });
  });

  it('uses an event on another day when today has no more', () => {
    const tomorrow = makeEvent({ start: '2026-11-28T08:00:00Z', end: '2026-11-28T09:00:00Z' });
    expect(nowAndNext([at(8, '06:00', '07:00')], tomorrow, NOW).next).toBe(tomorrow);
  });

  it('does not count an all-day entry as a running class', () => {
    const allDay = makeEvent({ start: '2026-11-26T23:00:00Z', end: '2026-11-27T23:00:00Z' });
    expect(nowAndNext([allDay], null, NOW)).toEqual({ running: [], next: null });
  });
});

describe('eventMeta', () => {
  it('joins exam marker, course type, LVA number and lecturer', () => {
    const event = makeEvent({
      kind: 'exam',
      course_type: 'VU',
      lva_nr: '999.001',
      lecturer: 'A. Lecturer',
    });
    expect(eventMeta(event)).toBe('Prüfung · VU · LVA 999.001 · A. Lecturer');
  });

  it('shows only the parts that are present', () => {
    expect(eventMeta(makeEvent({ course_type: 'VO', lva_nr: null }))).toBe('VO');
  });

  it('is empty when no parts are present', () => {
    expect(eventMeta(makeEvent({ lva_nr: null }))).toBe('');
  });
});

describe('eventSummary', () => {
  it('reads title, time range and a fallback room', () => {
    expect(eventSummary(makeEvent())).toBe('Seminar Testing, 10:15–11:45, no room given');
  });

  it('adds the status label for a cancelled event', () => {
    const event = makeEvent({ room: HS18, status: 'cancelled' });
    expect(eventSummary(event)).toBe('Seminar Testing, 10:15–11:45, HS 18, Cancelled or removed');
  });

  it('uses the location when there is no room, and names the move', () => {
    const event = makeEvent({ location: 'Audimax', status: 'moved' });
    expect(eventSummary(event)).toBe('Seminar Testing, 10:15–11:45, Audimax, Moved');
  });
});
