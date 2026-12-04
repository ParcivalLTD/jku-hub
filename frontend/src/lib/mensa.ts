import type { Dish, DishPrice, Restaurant } from './api/types';
import { dateKey } from './time';

/** "€ 5.40" */
export function formatPrice(price: number): string {
  return Number.isFinite(price) ? `€ ${price.toFixed(2)}` : '€ ?';
}

/** "€ 5.40", or "Studierende € 4.90 · Bedienstete € 6.10"; empty without prices. */
export function priceText(prices: readonly DishPrice[]): string {
  return prices
    .map(({ label, price }) => {
      const name = label?.trim();
      return name ? `${name} ${formatPrice(price)}` : formatPrice(price);
    })
    .join(' · ');
}

/** "Allergens: A, C, G", or empty when none are given. */
export function allergenText(dish: Pick<Dish, 'allergens'>): string {
  const list = dish.allergens.map((a) => a.trim()).filter(Boolean);
  return list.length > 0 ? `Allergens: ${list.join(', ')}` : '';
}

export type RestaurantState = 'closed' | 'menu' | 'none';

/** Closed (with a reason), with a menu, or nothing published. */
export function restaurantState(restaurant: Restaurant): RestaurantState {
  if (restaurant.closed_reason?.trim()) return 'closed';
  return restaurant.groups.some((group) => group.dishes.length > 0) ? 'menu' : 'none';
}

/** The groups that contain a dish. */
export function filledGroups(restaurant: Restaurant): Restaurant['groups'] {
  return restaurant.groups.filter((group) => group.dishes.length > 0);
}

export type MenuAge = 'today' | 'older' | 'unknown';

/**
 * The API does not say which day a menu is for, only when it was read. A menu read on an earlier
 * day may be out of date.
 */
export function menuAge(asOf: string | null, todayKey: string): MenuAge {
  const key = asOf ? dateKey(asOf) : '';
  if (!key) return 'unknown';
  return key < todayKey ? 'older' : 'today';
}

export interface CompactRestaurant {
  name: string;
  /** The reason it is closed, or null. */
  closed: string | null;
  /** The first few dishes. */
  dishes: string[];
  /** How many more there are. */
  more: number;
}

/**
 * For the card on Today: restaurants that are closed or have a menu, with their first dishes.
 * Empty when no restaurant has anything to show.
 */
export function compactMenu(restaurants: readonly Restaurant[], max = 3): CompactRestaurant[] {
  return restaurants.flatMap((restaurant): CompactRestaurant[] => {
    const state = restaurantState(restaurant);
    if (state === 'none') return [];
    if (state === 'closed') {
      return [
        {
          name: restaurant.name,
          closed: restaurant.closed_reason?.trim() ?? '',
          dishes: [],
          more: 0,
        },
      ];
    }
    const names = restaurant.groups.flatMap((group) => group.dishes.map((dish) => dish.name));
    return [
      {
        name: restaurant.name,
        closed: null,
        dishes: names.slice(0, max),
        more: Math.max(0, names.length - max),
      },
    ];
  });
}
