import { describe, expect, it } from 'vitest';
import { activeIndex, currentOf, MORE_NAV, NAV, SETTINGS, TABS, titleOf, TOOLS } from './shell';

describe('currentOf', () => {
  it('marks the area itself as the page', () => {
    expect(currentOf('/today', '/today')).toBe('page');
    expect(currentOf('/', '/')).toBe('page');
  });

  it('marks an area as current on a page below it', () => {
    expect(currentOf('/courses/123-ws', '/courses')).toBe('true');
  });

  it('never marks Ask as above every page', () => {
    expect(currentOf('/today', '/')).toBeUndefined();
  });

  it('does not take a longer name for a page below', () => {
    expect(currentOf('/weeks', '/week')).toBeUndefined();
  });
});

describe('activeIndex', () => {
  it('finds the first current place', () => {
    expect(activeIndex([undefined, 'true', 'page'])).toBe(1);
  });

  it('is -1 where nothing is current', () => {
    expect(activeIndex([undefined, undefined])).toBe(-1);
  });
});

describe('places', () => {
  it('puts Ask, Today, Week and Deadlines on the tab bar', () => {
    expect(TABS.map((item) => item.label)).toEqual(['Ask', 'Today', 'Week', 'Deadlines']);
  });

  it('keeps every other place under More, so that none is lost on narrow screens', () => {
    const tabbed = new Set<string>(TABS.map((item) => item.path));
    const more = new Set<string>(MORE_NAV.map((item) => item.path));
    for (const item of NAV) expect(tabbed.has(item.path) !== more.has(item.path)).toBe(true);
    expect(tabbed.size + more.size).toBe(NAV.length);
  });

  it('has a unique path for every place', () => {
    const paths = [...NAV, ...TOOLS, SETTINGS].map((item) => item.path);
    expect(new Set(paths).size).toBe(paths.length);
  });
});

describe('titleOf', () => {
  it('names a chat without a title', () => {
    expect(titleOf({ title: '  ' })).toBe('Untitled chat');
    expect(titleOf({ title: ' Exams ' })).toBe('Exams');
  });
});
