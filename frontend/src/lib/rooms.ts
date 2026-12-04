import type { Building, Hall } from './api/types';

/** Lower case, without accents and spaces, so that "Hörsaal 1", "horsaal1" and "HÖRSAAL 1" match. */
export function fold(text: string): string {
  return text
    .normalize('NFD')
    .replace(/\p{M}/gu, '')
    .toLocaleLowerCase('de-AT')
    .replace(/ß/g, 'ss')
    .replace(/\s+/g, '');
}

/** Does any of the fields contain the query? An empty query matches everything. */
export function matches(query: string, ...fields: (string | null | undefined)[]): boolean {
  const needle = fold(query);
  if (!needle) return true;
  return fields.some((field) => typeof field === 'string' && fold(field).includes(needle));
}

export function filterHalls(halls: readonly Hall[], query: string): Hall[] {
  return halls.filter((hall) => matches(query, hall.name, hall.code, hall.building_name));
}

/** The building part of a room number: "s3" of "S3 048", "k" of "K 269A"; null for other text. */
export function buildingOfRoom(query: string): string | null {
  const match = /^(\p{L}+\d?)\s*\d{3}\p{L}?$/u.exec(query.trim());
  return match?.[1] ? fold(match[1]) : null;
}

/** By name or prefix; a room number finds its building. */
export function filterBuildings(buildings: readonly Building[], query: string): Building[] {
  const prefix = buildingOfRoom(query);
  return buildings.filter(
    (building) =>
      matches(query, building.prefix, building.name) || fold(building.prefix) === prefix,
  );
}

/** The API refuses longer queries. */
export const MAX_LOOKUP = 60;

/** What is sent to the room lookup: spaces tidied, or empty when there is nothing to look up. */
export function lookupQuery(text: string): string {
  return text.replace(/\s+/g, ' ').trim().slice(0, MAX_LOOKUP).trim();
}

/** "2 of 24 lecture halls", "24 lecture halls" */
export function countText(shown: number, total: number, noun: string, plural: string): string {
  const word = total === 1 ? noun : plural;
  return shown === total ? `${total} ${word}` : `${shown} of ${total} ${word}`;
}
