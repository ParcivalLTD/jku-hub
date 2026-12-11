// What the app shell links to, shared by the rail (wide screens) and the tab bar with its More
// sheet (narrow screens). Pure, so that it can be tested without a browser.
import type { IconName } from './Icon.svelte';

export const NAV = [
  { path: '/(app)', label: 'Ask', icon: 'chat' },
  { path: '/(app)/today', label: 'Today', icon: 'today' },
  { path: '/(app)/week', label: 'Week', icon: 'week' },
  { path: '/(app)/deadlines', label: 'Deadlines', icon: 'flag' },
  { path: '/(app)/exams', label: 'Exams', icon: 'exam' },
  { path: '/(app)/grades', label: 'Grades', icon: 'grades' },
  { path: '/(app)/courses', label: 'Courses', icon: 'book' },
  { path: '/(app)/news', label: "What's new", icon: 'news' },
] as const satisfies readonly { path: string; label: string; icon: IconName }[];

export const TOOLS = [
  { path: '/(app)/planner', label: 'Planner', icon: 'planner' },
  { path: '/(app)/mensa', label: 'Mensa', icon: 'mensa' },
  { path: '/(app)/rooms', label: 'Rooms', icon: 'door' },
  { path: '/(app)/timer', label: 'Timer', icon: 'stopwatch' },
] as const satisfies readonly { path: string; label: string; icon: IconName }[];

export const SETTINGS = { path: '/(app)/settings', label: 'Settings', icon: 'sliders' } as const;

export type NavItem = (typeof NAV)[number] | (typeof TOOLS)[number] | typeof SETTINGS;

/** The first four places get a tab of their own on narrow screens; the rest are under More. */
export const TAB_COUNT = 4;
export const TABS = NAV.slice(0, TAB_COUNT);
export const MORE_NAV = NAV.slice(TAB_COUNT);

/** How many saved chats the shell lists. */
export const RECENT = 15;

export type Current = 'page' | 'true' | undefined;

/** "page" on the area's own page, "true" on a page below it, such as a single course. */
export function currentOf(pathname: string, path: string): Current {
  if (pathname === path) return 'page';
  return path !== '/' && pathname.startsWith(`${path}/`) ? 'true' : undefined;
}

/** Where the sliding indicator sits: the first current place, or -1 for none. */
export function activeIndex(currents: readonly Current[]): number {
  return currents.findIndex((current) => current !== undefined);
}

export const titleOf = (thread: { title: string }): string =>
  thread.title.trim() || 'Untitled chat';
