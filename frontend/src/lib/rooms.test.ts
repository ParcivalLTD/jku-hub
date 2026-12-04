import { describe, expect, it } from 'vitest';
import {
  buildingOfRoom,
  countText,
  filterBuildings,
  filterHalls,
  fold,
  lookupQuery,
  matches,
  MAX_LOOKUP,
} from './rooms';

const halls = [
  { name: 'Hörsaal 1', code: 'HS1', building_name: 'Hauptgebäude', map_url: null },
  { name: 'Seminarraum 2', code: 'S2', building_name: 'Science Park', map_url: null },
  { name: 'Labor', code: null, building_name: null, map_url: null },
];

const buildings = [
  { prefix: 'UK', name: 'Universitätsstraße', map_url: null },
  { prefix: 'ST', name: 'Science Tower', map_url: null },
];

describe('fold', () => {
  it.each([
    ['Hörsaal 1', 'horsaal1'],
    ['HÖRSAAL 1', 'horsaal1'],
    ['Ärger', 'arger'],
    ['Straße', 'strasse'],
    ['Ab cd\te\nf', 'abcdef'],
    ['', ''],
  ])('folds %j to %j', (input, expected) => {
    expect(fold(input)).toBe(expected);
  });
});

describe('matches', () => {
  it('matches everything for an empty query', () => {
    expect(matches('')).toBe(true);
    expect(matches('', null)).toBe(true);
  });

  it('matches a blank query, since it folds to nothing', () => {
    expect(matches('   ', 'Labor')).toBe(true);
  });

  it('matches a substring of a field, ignoring case, accents and spaces', () => {
    expect(matches('HÖR', 'Hörsaal 1')).toBe(true);
    expect(matches('hör saal', 'Hörsaal 1')).toBe(true);
  });

  it('does not match when no field contains the query', () => {
    expect(matches('zzz', 'Hörsaal 1', 'HS1')).toBe(false);
  });

  it('ignores null and undefined fields', () => {
    expect(matches('x', null, undefined)).toBe(false);
    expect(matches('labor', null, undefined, 'Labor')).toBe(true);
  });

  it('matches when any one of the fields contains the query', () => {
    expect(matches('s2', 'Hörsaal 1', 'Seminarraum 2', 'S2')).toBe(true);
  });
});

describe('filterHalls', () => {
  it('matches by name', () => {
    expect(filterHalls(halls, 'hörsaal')).toEqual([halls[0]]);
  });

  it('matches by code', () => {
    expect(filterHalls(halls, 'hs1')).toEqual([halls[0]]);
  });

  it('matches by building name', () => {
    expect(filterHalls(halls, 'hauptgeb')).toEqual([halls[0]]);
    expect(filterHalls(halls, 'science park')).toEqual([halls[1]]);
  });

  it('keeps every hall for an empty query', () => {
    expect(filterHalls(halls, '')).toEqual(halls);
  });

  it('returns nothing when no hall matches', () => {
    expect(filterHalls(halls, 'nothing')).toEqual([]);
  });

  it('returns nothing for an empty list', () => {
    expect(filterHalls([], 'labor')).toEqual([]);
  });
});

describe('filterBuildings', () => {
  it('matches by prefix', () => {
    expect(filterBuildings(buildings, 'uk')).toEqual([buildings[0]]);
  });

  it('matches by name', () => {
    expect(filterBuildings(buildings, 'Universitätsstraße')).toEqual([buildings[0]]);
    expect(filterBuildings(buildings, 'tower')).toEqual([buildings[1]]);
  });

  it('keeps every building for an empty query', () => {
    expect(filterBuildings(buildings, '')).toEqual(buildings);
  });

  it('returns nothing when no building matches', () => {
    expect(filterBuildings(buildings, 'nothing')).toEqual([]);
  });
});

describe('MAX_LOOKUP', () => {
  it('is 60', () => {
    expect(MAX_LOOKUP).toBe(60);
  });
});

describe('lookupQuery', () => {
  it.each([
    ['  Hörsaal   1  ', 'Hörsaal 1'],
    ['a\n\tb', 'a b'],
    ['Labor', 'Labor'],
  ])('tidies %j to %j', (input, expected) => {
    expect(lookupQuery(input)).toBe(expected);
  });

  it.each(['', '   ', '\n\t'])('is empty for blank input %j', (input) => {
    expect(lookupQuery(input)).toBe('');
  });

  it('cuts a long query to MAX_LOOKUP characters', () => {
    const result = lookupQuery('x'.repeat(MAX_LOOKUP + 10));
    expect(result).toBe('x'.repeat(MAX_LOOKUP));
  });

  it('trims again after cutting', () => {
    expect(lookupQuery(`${'a'.repeat(59)} bcd`)).toBe('a'.repeat(59));
  });

  it('collapses long runs of spaces before cutting', () => {
    expect(lookupQuery(`a${' '.repeat(100)}b`)).toBe('a b');
  });
});

describe('countText', () => {
  const noun = 'lecture hall';
  const plural = 'lecture halls';

  it('uses the singular noun for exactly one item', () => {
    expect(countText(1, 1, noun, plural)).toBe('1 lecture hall');
  });

  it('uses the plural noun for everything else', () => {
    expect(countText(24, 24, noun, plural)).toBe('24 lecture halls');
    expect(countText(0, 0, noun, plural)).toBe('0 lecture halls');
  });

  it('says how many are shown when some are hidden', () => {
    expect(countText(2, 24, noun, plural)).toBe('2 of 24 lecture halls');
    expect(countText(1, 2, noun, plural)).toBe('1 of 2 lecture halls');
  });

  it('uses the singular noun for the total when only one exists and none is shown', () => {
    expect(countText(0, 1, 'building', 'buildings')).toBe('0 of 1 building');
  });
});

describe('buildingOfRoom', () => {
  it.each([
    ['S3 048', 's3'],
    ['s3048', 's3'],
    ['K 269A', 'k'],
    ['  ÖH 001 ', 'oh'],
  ])('finds the building of %j', (query, prefix) => {
    expect(buildingOfRoom(query)).toBe(prefix);
  });

  it.each(['Kepler', 'HS 1', 'S3', '048', ''])('finds none in %j', (query) => {
    expect(buildingOfRoom(query)).toBeNull();
  });

  it('lets a room number find its building in the list', () => {
    const list = [...buildings, { prefix: 'S3', name: 'Science Park 3', map_url: null }];
    expect(filterBuildings(list, 's3 048').map((b) => b.prefix)).toEqual(['S3']);
  });
});
