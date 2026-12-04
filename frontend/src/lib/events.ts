import type { Change, ChangeItemType, ChangeKind, EventStatus, HubEvent } from './api/types';
import { phaseOf } from './countdown';
import { dateKey, formatDateTime, formatRange, formatTimeRange, toMs, type Instant } from './time';
import { isAllDay } from './weekLayout';

/** "Cancelled" only ever means that the event is no longer in KUSSS, so it is worded that way. */
export const STATUS_LABEL: Record<EventStatus, string> = {
  scheduled: '',
  cancelled: 'Cancelled or removed',
  moved: 'Moved',
  room_changed: 'Room changed',
  new: 'New',
};

export function statusLabel(event: Pick<HubEvent, 'status' | 'change'>): string {
  // The API reports an event that came back as "new".
  if (event.status === 'new' && event.change?.kind === 'restored') return 'Back in KUSSS';
  return (STATUS_LABEL as Record<string, string>)[event.status] ?? '';
}

/** In a mixed list the label alone has to say what kind of thing changed. */
const CHANGE_LABEL: Record<ChangeItemType, Partial<Record<ChangeKind, string>>> = {
  event: {
    added: 'New in the timetable',
    removed: 'Cancelled or removed',
    moved: 'Moved',
    room_changed: 'Room changed',
    restored: 'Back in KUSSS',
    updated: 'Details changed',
  },
  deadline: {
    added: 'New deadline',
    removed: 'Deadline removed',
    moved: 'Due date changed',
    restored: 'Deadline is back',
    updated: 'Deadline changed',
  },
  grade: {
    added: 'New grade',
    removed: 'Grade no longer listed',
    restored: 'Grade listed again',
    updated: 'Grade changed',
  },
  exam: {
    added: 'New exam',
    removed: 'Exam cancelled or removed',
    moved: 'Exam moved',
    room_changed: 'Exam room changed',
    restored: 'Exam is back',
    updated: 'Exam details changed',
  },
  activity: {
    added: 'New in Moodle',
    removed: 'No longer in Moodle',
    restored: 'Back in Moodle',
    updated: 'Changed in Moodle',
  },
};

export function changeLabel(kind: ChangeKind, itemType: ChangeItemType): string {
  // Both come from the API, so neither is certain to be listed.
  const labels = Object.hasOwn(CHANGE_LABEL, itemType) ? CHANGE_LABEL[itemType] : {};
  return (Object.hasOwn(labels, kind) ? labels[kind] : undefined) ?? 'Changed';
}

const UNKNOWN_ROOM = 'no room given';

/** The name KUSSS uses ("HS 18"), so that it matches what is written everywhere else. */
export function roomName(event: Pick<HubEvent, 'room' | 'location'>): string | null {
  return event.room?.raw || event.location || event.room?.code || null;
}

/** The room's other name, e.g. the room number "K 041B" of a lecture hall. */
export function otherRoomName(event: Pick<HubEvent, 'room' | 'location'>): string | null {
  const plain = (text: string): string => text.replace(/\s+/g, ' ').trim().toUpperCase();
  const name = roomName(event);
  if (!event.room || !name) return null;
  const others = [event.room.code, event.room.alias];
  return others.find((other) => other && plain(other) !== plain(name)) ?? null;
}

export interface OldNew {
  /** "Time", "Room" or "Due" */
  what: string;
  /** null when the API did not say. */
  from: string | null;
  to: string | null;
}

type Values = NonNullable<Change['old']>;

function rangeText(values: Values, other: Values | null, todayKey: string): string | null {
  if (!values.start) return null;
  if (!values.end) return formatDateTime(values.start, todayKey);
  // Same day on both sides: the date would only be noise.
  const sameDay = other?.start !== undefined && dateKey(other.start) === dateKey(values.start);
  return sameDay
    ? formatTimeRange(values.start, values.end)
    : formatRange(values.start, values.end, todayKey);
}

/** What changed, as old and new values ready for display. */
export function oldAndNew(change: Change, now: Instant): OldNew[] {
  const todayKey = dateKey(now);
  const before = change.old ?? {};
  const after = change.new ?? {};
  const rows: OldNew[] = [];

  const timeFrom = rangeText(before, change.new, todayKey);
  const timeTo = rangeText(after, change.old, todayKey);
  if (timeFrom !== timeTo) rows.push({ what: 'Time', from: timeFrom, to: timeTo });

  const dueFrom = before.due ? formatDateTime(before.due, todayKey) : null;
  const dueTo = after.due ? formatDateTime(after.due, todayKey) : null;
  if (dueFrom !== dueTo) rows.push({ what: 'Due', from: dueFrom, to: dueTo });

  const mentionsRoom = 'location' in before || 'location' in after;
  const bothSides = change.old !== null && change.new !== null;
  if (mentionsRoom) {
    const roomFrom = before.location ?? (bothSides ? UNKNOWN_ROOM : null);
    const roomTo = after.location ?? (bothSides ? UNKNOWN_ROOM : null);
    if (roomFrom !== roomTo) rows.push({ what: 'Room', from: roomFrom, to: roomTo });
  }
  return rows;
}

/** What a moved or room-changed event was before, or null where nothing changed or is known. */
export function oldTimeAndRoom(
  event: HubEvent,
  now: Instant,
): { time: string | null; room: string | null } {
  if (!event.change || (event.status !== 'moved' && event.status !== 'room_changed')) {
    return { time: null, room: null };
  }
  const rows = oldAndNew(event.change, now);
  const from = (what: string): string | null => rows.find((r) => r.what === what)?.from ?? null;
  return { time: from('Time'), room: from('Room') };
}

/** "VO · LVA 353.020 · A. Lecturer" */
export function eventMeta(event: HubEvent): string {
  const parts: string[] = [];
  if (event.kind === 'exam') parts.push('Prüfung');
  if (event.course_type) parts.push(event.course_type);
  if (event.lva_nr) parts.push(`LVA ${event.lva_nr}`);
  if (event.lecturer) parts.push(event.lecturer);
  return parts.join(' · ');
}

export interface NowAndNext {
  running: HubEvent[];
  next: HubEvent | null;
}

/** The API's next_event is never a running one, so running classes come from today's list. */
export function nowAndNext(
  today: readonly HubEvent[],
  nextEvent: HubEvent | null,
  now: Instant,
): NowAndNext {
  const active = today.filter((event) => event.status !== 'cancelled');
  const running = active.filter(
    (event) => phaseOf(event.start, event.end, now) === 'running' && !isAllDay(event),
  );
  const upcoming = [...active, ...(nextEvent ? [nextEvent] : [])]
    .filter((event) => phaseOf(event.start, event.end, now) === 'upcoming')
    .sort((a, b) => toMs(a.start) - toMs(b.start) || a.id - b.id);
  return { running, next: upcoming[0] ?? null };
}

/** One line for screen readers and tooltips. */
export function eventSummary(event: HubEvent): string {
  const room = roomName(event);
  return [
    event.title,
    formatTimeRange(event.start, event.end),
    room ?? UNKNOWN_ROOM,
    statusLabel(event),
  ]
    .filter(Boolean)
    .join(', ');
}
