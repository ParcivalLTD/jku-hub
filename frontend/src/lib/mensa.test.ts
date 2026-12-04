import { describe, expect, it } from 'vitest';
import {
  allergenText,
  compactMenu,
  filledGroups,
  formatPrice,
  menuAge,
  priceText,
  restaurantState,
} from './mensa';

const dish = (name: string) => ({ name, sides: null, prices: [], allergens: [], category: null });

const group = (...dishes: ReturnType<typeof dish>[]) => ({ name: 'Group', dishes });

const restaurant = (
  name: string,
  closed_reason: string | null,
  groups: ReturnType<typeof group>[],
) => ({ name, closed_reason, groups });

describe('formatPrice', () => {
  it.each([
    [5.4, '€ 5.40'],
    [0, '€ 0.00'],
    [-1.5, '€ -1.50'],
    [1234.5, '€ 1234.50'],
  ])('formats %s as %j', (price, text) => {
    expect(formatPrice(price)).toBe(text);
  });

  it.each([Number.NaN, Number.POSITIVE_INFINITY, Number.NEGATIVE_INFINITY])(
    'shows a placeholder for %s',
    (price) => {
      expect(formatPrice(price)).toBe('€ ?');
    },
  );
});

describe('priceText', () => {
  it('is empty without prices', () => {
    expect(priceText([])).toBe('');
  });

  it('shows only the amount for a price without label', () => {
    expect(priceText([{ label: null, price: 4.5 }])).toBe('€ 4.50');
  });

  it.each(['', '   '])('shows only the amount for a blank label %j', (label) => {
    expect(priceText([{ label, price: 3 }])).toBe('€ 3.00');
  });

  it('puts the trimmed label before the amount', () => {
    expect(priceText([{ label: '  Gäste  ', price: 7 }])).toBe('Gäste € 7.00');
  });

  it('joins several prices with a middle dot', () => {
    expect(
      priceText([
        { label: 'Studierende', price: 4.9 },
        { label: 'Bedienstete', price: 6.1 },
      ]),
    ).toBe('Studierende € 4.90 · Bedienstete € 6.10');
  });

  it('uses the placeholder for an invalid price', () => {
    expect(priceText([{ label: 'A', price: Number.NaN }])).toBe('A € ?');
  });
});

describe('allergenText', () => {
  it('is empty when the dish has no allergens', () => {
    expect(allergenText({ allergens: [] })).toBe('');
  });

  it('lists the allergens', () => {
    expect(allergenText({ allergens: ['A', 'C', 'G'] })).toBe('Allergens: A, C, G');
  });

  it('drops blank entries and trims the rest', () => {
    expect(allergenText({ allergens: [' A ', '', '  ', 'G'] })).toBe('Allergens: A, G');
  });

  it('is empty when every entry is blank', () => {
    expect(allergenText({ allergens: ['   '] })).toBe('');
  });
});

describe('restaurantState', () => {
  it('is closed when a reason is given, even with dishes', () => {
    expect(restaurantState(restaurant('Mensa', 'Betriebsurlaub', [group(dish('Suppe'))]))).toBe(
      'closed',
    );
  });

  it.each(['', '   '])('is not closed for a blank reason %j', (reason) => {
    expect(restaurantState(restaurant('Mensa', reason, [group(dish('Suppe'))]))).toBe('menu');
    expect(restaurantState(restaurant('Mensa', reason, []))).toBe('none');
  });

  it('is none without groups', () => {
    expect(restaurantState(restaurant('Mensa', null, []))).toBe('none');
  });

  it('is none when every group is empty', () => {
    expect(restaurantState(restaurant('Mensa', null, [group(), group()]))).toBe('none');
  });

  it('is menu when any group has a dish', () => {
    expect(restaurantState(restaurant('Mensa', null, [group(), group(dish('Gulasch'))]))).toBe(
      'menu',
    );
  });
});

describe('filledGroups', () => {
  it('keeps only groups with dishes, in order', () => {
    const full = group(dish('Gulasch'));
    const alsoFull = group(dish('Salat'), dish('Suppe'));
    const result = filledGroups(restaurant('Mensa', null, [group(), full, group(), alsoFull]));
    expect(result).toHaveLength(2);
    expect(result[0]).toBe(full);
    expect(result[1]).toBe(alsoFull);
  });

  it('is empty when no group has dishes', () => {
    expect(filledGroups(restaurant('Mensa', null, [group()]))).toEqual([]);
  });

  it('is empty without groups', () => {
    expect(filledGroups(restaurant('Mensa', null, []))).toEqual([]);
  });
});

describe('menuAge', () => {
  it.each([null, ''])('is unknown for %j', (asOf) => {
    expect(menuAge(asOf, '2026-11-30')).toBe('unknown');
  });

  it('is unknown for a value that is not a date', () => {
    expect(menuAge('not a date', '2026-11-30')).toBe('unknown');
  });

  it('is older when read on an earlier day', () => {
    expect(menuAge('2026-11-28T10:00:00Z', '2026-11-30')).toBe('older');
  });

  it('is today when read on the same day', () => {
    expect(menuAge('2026-11-30T12:00:00Z', '2026-11-30')).toBe('today');
  });

  it('compares the Vienna calendar day, not the UTC day', () => {
    // 23:30 UTC on 29 Nov is 00:30 on 30 Nov in Vienna (CET, UTC+1).
    expect(menuAge('2026-11-29T23:30:00Z', '2026-11-30')).toBe('today');
    // 22:30 UTC on 29 Nov is still 23:30 on 29 Nov in Vienna.
    expect(menuAge('2026-11-29T22:30:00Z', '2026-11-30')).toBe('older');
  });

  it('uses summer time in Vienna (UTC+2)', () => {
    // 22:30 UTC on 1 Jul is 00:30 on 2 Jul in Vienna (CEST).
    expect(menuAge('2026-07-01T22:30:00Z', '2026-07-02')).toBe('today');
  });
});

describe('compactMenu', () => {
  it('is empty for no restaurants', () => {
    expect(compactMenu([])).toEqual([]);
  });

  it('skips restaurants with nothing published', () => {
    expect(compactMenu([restaurant('Leer', null, [group()])])).toEqual([]);
  });

  it('shows a closed restaurant with its trimmed reason and no dishes', () => {
    const result = compactMenu([
      restaurant('Mensa Ost', '  Betriebsurlaub  ', [group(dish('Suppe'))]),
    ]);
    expect(result).toEqual([{ name: 'Mensa Ost', closed: 'Betriebsurlaub', dishes: [], more: 0 }]);
  });

  it('shows every dish when there are at most three', () => {
    const result = compactMenu([restaurant('Mensa', null, [group(dish('A'), dish('B'))])]);
    expect(result).toEqual([{ name: 'Mensa', closed: null, dishes: ['A', 'B'], more: 0 }]);
  });

  it('shows the first three dishes across groups by default and counts the rest', () => {
    const result = compactMenu([
      restaurant('Mensa', null, [
        group(dish('A'), dish('B')),
        group(dish('C'), dish('D'), dish('E')),
      ]),
    ]);
    expect(result).toEqual([{ name: 'Mensa', closed: null, dishes: ['A', 'B', 'C'], more: 2 }]);
  });

  it('respects the max parameter', () => {
    const result = compactMenu(
      [restaurant('Mensa', null, [group(dish('A'), dish('B'), dish('C'), dish('D'), dish('E'))])],
      1,
    );
    expect(result).toEqual([{ name: 'Mensa', closed: null, dishes: ['A'], more: 4 }]);
  });

  it('shows no dishes but counts all of them when max is 0', () => {
    const result = compactMenu([restaurant('Mensa', null, [group(dish('A'), dish('B'))])], 0);
    expect(result).toEqual([{ name: 'Mensa', closed: null, dishes: [], more: 2 }]);
  });

  it('keeps the order of restaurants and skips the ones with nothing to show', () => {
    const result = compactMenu([
      restaurant('Erste', 'Geschlossen', []),
      restaurant('Zweite', null, []),
      restaurant('Dritte', null, [group(dish('Suppe'))]),
    ]);
    expect(result.map((r) => r.name)).toEqual(['Erste', 'Dritte']);
  });
});
