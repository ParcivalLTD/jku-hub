// Mirrors docs/api.md. Change the contract there first.

export interface Room {
  raw: string;
  code: string | null;
  building_prefix: string | null;
  building_name: string | null;
  map_url: string | null;
  alias: string | null;
}

export type EventStatus = 'scheduled' | 'cancelled' | 'moved' | 'room_changed' | 'new';
export type EventKind = 'course' | 'exam' | 'other';

export interface HubEvent {
  id: number;
  kind: EventKind;
  title: string;
  lva_nr: string | null;
  course_type: string | null;
  lecturer: string | null;
  start: string;
  end: string;
  location: string | null;
  room: Room | null;
  status: EventStatus;
  change: Change | null;
  source: string;
  /** null: no known course. */
  course_key: string | null;
}

export type ChangeKind = 'added' | 'removed' | 'moved' | 'room_changed' | 'restored' | 'updated';

export type ChangeItemType = 'event' | 'deadline' | 'grade' | 'exam' | 'activity';

export interface ChangeValues {
  start?: string;
  end?: string;
  location?: string | null;
  due?: string;
}

export interface Change {
  id: number;
  kind: ChangeKind;
  item_type: ChangeItemType;
  item_id: number;
  title: string;
  detected_at: string;
  old: ChangeValues | null;
  new: ChangeValues | null;
}

export type DeadlineModule =
  'assign' | 'quiz' | 'checkmark' | 'lesson' | 'workshop' | 'forum' | 'other';

export interface Deadline {
  id: number;
  title: string;
  module: DeadlineModule;
  course_name: string | null;
  lva_nrs: string[];
  due: string;
  url: string | null;
  done: boolean;
  hidden: boolean;
  overdue: boolean;
  /** true: in Moodle's timeline; false: was there, no longer; null: plain calendar entry. */
  moodle_open: boolean | null;
  first_seen_at: string;
  source: string;
  course_key: string | null;
}

export interface DeadlinePatch {
  done?: boolean;
  hidden?: boolean;
}

export type ConnectorHealth = 'ok' | 'degraded' | 'auth_required' | 'broken' | 'never_run';

export interface Connector {
  name: string;
  label: string;
  health: ConnectorHealth;
  last_success_at: string | null;
  last_error: string | null;
  last_error_at: string | null;
  next_run_at: string | null;
  running: boolean;
}

export interface SessionInfo {
  authenticated: boolean;
  password_set: boolean;
}

export interface News {
  changes: Change[];
  deadlines: Deadline[];
}

export interface TodayResponse {
  now: string;
  next_event: HubEvent | null;
  minutes_until_next: number | null;
  today: HubEvent[];
  deadlines_72h: Deadline[];
  new_since_last_visit: News;
  last_visit_at: string | null;
}

export interface WeekDay {
  date: string;
  events: HubEvent[];
}

export interface WeekResponse {
  week_start: string;
  days: WeekDay[];
  changes: Change[];
}

export interface SyncResponse {
  started: string[];
}

// -- milestone 2 -------------------------------------------------------------------------------

export interface Grade {
  id: number;
  title: string;
  course_type: string | null;
  lva_nr: string | null;
  term: string | null;
  course_key: string | null;
  /** As given by JKU. */
  grade: string;
  grade_short: string | null;
  numeric: boolean;
  positive: boolean;
  counts_for_average: boolean;
  ects: number;
  /** YYYY-MM-DD */
  graded_on: string;
  /** Recognised from elsewhere. */
  recognised: boolean;
  /** Curriculum module, null if not matched. */
  module: string | null;
  first_seen_at: string;
}

/** ECTS-weighted. */
export interface Average {
  value: number | null;
  ects: number;
  count: number;
}

export interface GradesResponse {
  grades: Grade[];
  average: Average;
  average_by_term: { term: string; average: Average }[];
  as_of: string | null;
}

export type CourseStatus = 'done' | 'current' | 'open';

export interface CurriculumCourse {
  title: string;
  course_type: string | null;
  ects: number;
  status: CourseStatus;
  course_key: string | null;
}

export interface CurriculumModule {
  name: string;
  ects_required: number;
  ects_done: number;
  courses: CurriculumCourse[];
}

export interface Steop {
  state: string | null;
  done: number | null;
  required: number | null;
}

export interface Progress {
  programme: string | null;
  version: string | null;
  /** null until the curriculum is known. */
  ects_total: number | null;
  ects_done: number;
  /** Positive grades that match no curriculum entry. */
  unmatched: Grade[];
  modules: CurriculumModule[];
  steop: Steop | null;
  as_of: string | null;
}

export interface Exam {
  id: number;
  title: string;
  lva_nr: string | null;
  term: string | null;
  course_key: string | null;
  course_type: string | null;
  start: string;
  end: string | null;
  location: string | null;
  room: Room | null;
  mode: string | null;
  /** true: myJKU reports SIGNON; false: no state; null: a state JKU Hub does not know. */
  registered: boolean | null;
  /** Raw value from myJKU. */
  registration_state: string | null;
  registration_begin: string | null;
  registration_end: string | null;
  unregister_deadline: string | null;
  registrations: number | null;
  max_registrations: number | null;
  status: EventStatus;
  change: Change | null;
}

export interface TermDates {
  term: string;
  kind: string;
  label: string;
  start: string;
  end: string;
}

export interface ExamsResponse {
  exams: Exam[];
  term_dates: TermDates[];
  as_of: string | null;
}

export interface CourseSummary {
  key: string;
  term: string;
  lva_nr: string;
  title: string;
  course_type: string | null;
  ects: number | null;
  lecturers: string[];
  moodle_url: string | null;
  next_event: HubEvent | null;
  open_deadlines: number;
  grade: string | null;
}

export interface CoursesResponse {
  /** Newest first. */
  terms: string[];
  term: string | null;
  courses: CourseSummary[];
}

export interface Activity {
  id: number;
  name: string;
  module: string;
  url: string | null;
  first_seen_at: string;
  is_new: boolean;
}

export interface CourseSection {
  title: string | null;
  activities: Activity[];
}

export interface CourseDetail extends CourseSummary {
  hours_per_week: number | null;
  events: HubEvent[];
  exams: Exam[];
  deadlines: Deadline[];
  grades: Grade[];
  sections: CourseSection[];
  /** Last successful Moodle content sync. */
  content_as_of: string | null;
}

export interface NewsChange extends Change {
  course_key: string | null;
  url: string | null;
}

export interface NewsResponse {
  /** Newest first. */
  changes: NewsChange[];
  next_before: number | null;
  last_visit_at: string | null;
}

export type SearchKind = 'course' | 'event' | 'deadline' | 'exam' | 'grade' | 'activity';

export interface SearchHit {
  kind: SearchKind;
  id: number;
  title: string;
  subtitle: string;
  course_key: string | null;
  url: string | null;
}

// -- milestone 3 -------------------------------------------------------------------------------

export interface DishPrice {
  /** null: no label, e.g. a plain price. */
  label: string | null;
  price: number;
}

export interface Dish {
  name: string;
  sides: string | null;
  prices: DishPrice[];
  allergens: string[];
  category: string | null;
}

export interface Restaurant {
  name: string;
  closed_reason: string | null;
  groups: { name: string; dishes: Dish[] }[];
}

export interface MensaResponse {
  restaurants: Restaurant[];
  as_of: string | null;
}

export interface Hall {
  name: string;
  code: string | null;
  building_name: string | null;
  map_url: string | null;
}

export interface Building {
  prefix: string;
  name: string;
  map_url: string | null;
}

export interface RoomsResponse {
  halls: Hall[];
  buildings: Building[];
}

export interface PlanCourse {
  title: string;
  course_type: string | null;
  ects: number;
  /** Studienhandbuch page, null when none is known. */
  page_id: number | null;
  status: CourseStatus;
  course_key: string | null;
  planned_term: string | null;
  plan_id: number | null;
}

export interface PlanModule {
  name: string;
  ects_required: number;
  ects_done: number;
  ects_planned: number;
  courses: PlanCourse[];
}

export interface Planner {
  /** null: curriculum not known yet. */
  programme: string | null;
  version: string | null;
  current_term: string;
  /** The current term and the next 7. */
  terms: string[];
  modules: PlanModule[];
  /** Planned ECTS per term. */
  by_term: { term: string; ects: number }[];
}

export interface PlanItemBody {
  term: string;
  title: string;
  course_type: string | null;
}

export interface CourseInfo {
  page_id: number;
  title: string;
  code: string | null;
  url: string;
  /** As given by the Studienhandbuch. */
  fields: { label: string; text: string }[];
  /** Raw text, never judged. */
  prerequisites: string | null;
  fetched_at: string;
}

export interface StudySession {
  id: number;
  course_key: string | null;
  course_title: string | null;
  note: string | null;
  started_at: string;
  ended_at: string | null;
  minutes: number;
}

export interface Timer {
  running: StudySession | null;
  today_minutes: number;
  week: { date: string; minutes: number }[];
  /** Last 30 days. */
  by_course: { course_key: string | null; title: string | null; minutes: number }[];
  /** Newest first, at most 50. */
  sessions: StudySession[];
}

export interface StartBody {
  course_key?: string;
  note?: string;
}

// -- milestone 3, part 2 -----------------------------------------------------------------------

export interface FeedSettings {
  enabled: boolean;
  /** e.g. "/feed/<secret>.ics"; null when the feed is off. */
  path: string | null;
}

export interface NotificationSettings {
  configured: boolean;
  /** "ntfy.example.org/jkuhub-…": host and topic, never a token. */
  target: string | null;
  /** Whether messages name courses, grades and rooms (JKU_HUB_NTFY_DETAILS). */
  details: boolean;
  last_sent_at: string | null;
  last_error: string | null;
  /** Why JKU Hub refuses to send to the target, e.g. the public ntfy.sh. */
  refused: string | null;
}

export interface Settings {
  feed: FeedSettings;
  notifications: NotificationSettings;
  moodle_content: boolean;
}

// -- Moodle file downloads (per course, only on request) ----------------------------------------

export interface DownloadedFile {
  /** Relative to the course folder, "/"-separated, e.g. "Übungen/Blatt 1.pdf". */
  path: string;
  /** Moodle name of the resource or folder it came from. */
  activity: string;
  /** Bytes. */
  size: number;
  downloaded_at: string;
  /** false: the file was deleted or moved on this computer. */
  on_disk: boolean;
}

export interface MoodleFiles {
  moodle_course_id: number;
  /** Moodle course name. */
  name: string;
  /** Absolute path on the computer running JKU Hub. */
  folder: string;
  /** Sorted by path. */
  files: DownloadedFile[];
}

export type DownloadState = 'running' | 'done' | 'stopped' | 'failed';

export interface DownloadJob {
  id: number;
  course_key: string;
  state: DownloadState;
  started_at: string;
  finished_at: string | null;
  /** Moodle pages opened so far: each one counts as "viewed". */
  opened: number;
  /** Files written (new or changed). */
  downloaded: number;
  /** Files fetched again but identical to the copy on disk. */
  unchanged: number;
  /** Name of the activity being fetched. */
  current: string | null;
  /** Per-item problems; the job goes on (at most 50). */
  problems: string[];
  /** Why the job failed or stopped early, e.g. "JKU login needed". */
  error: string | null;
}

export interface CourseFilesResponse {
  /** Empty when the course has no Moodle course. */
  courses: MoodleFiles[];
  /** The latest job of this course since JKU Hub started. */
  job: DownloadJob | null;
  /** Course key of a download running for another course. */
  busy_with: string | null;
}

// -- Chat with Claude ---------------------------------------------------------------------------

export interface ChatUsage {
  answers: number;
  input_tokens: number;
  output_tokens: number;
  cache_read_tokens: number;
  cache_write_tokens: number;
}

export interface ChatStatus {
  enabled: boolean;
  model: string;
  /** What is missing before the chat can answer, e.g. the API key; null when it is set up. */
  setup: string | null;
  usage_month: ChatUsage;
}

export interface ChatThreadInfo {
  id: number;
  title: string;
  updated_at: string;
}

export type ChatTurn =
  | { role: 'user'; text: string; at: string }
  | { role: 'assistant'; text: string; tools: string[]; notice: string | null; at: string };

/** A question may have no answer after it: it failed or was stopped. */
export interface ChatThread {
  id: number;
  title: string;
  turns: ChatTurn[];
}

/** One line of the answer stream of POST /api/chat/ask. */
export type ChatEvent =
  /** Always first. */
  | { type: 'thread'; id: number; title: string }
  | { type: 'tool'; label: string }
  /** Appended in order. */
  | { type: 'text'; text: string }
  | { type: 'notice'; text: string }
  /** The question, and a partial answer, stay saved on the server. */
  | { type: 'error'; message: string }
  /** Always last, also after an error. */
  | { type: 'done' };

export interface AskBody {
  /** null or missing: a new thread. */
  thread_id?: number | null;
  /** 1 to 4000 characters. */
  question: string;
}
