// Terms are written the way JKU writes them: "2030W" (winter) or "2030S" (summer).

const TERM = /^(\d{4})([WS])$/;

/** Half-years since year 0, or null for anything that is not a term. */
function termNumber(term: string | null): number | null {
  const match = TERM.exec(term ?? '');
  return match ? Number(match[1]) * 2 + (match[2] === 'W' ? 1 : 0) : null;
}

export function isTerm(text: string | null): text is string {
  return termNumber(text) !== null;
}

/** Newest first; unknown ones after all terms, "no term" last. */
export function compareTerms(a: string | null, b: string | null): number {
  const x = termNumber(a);
  const y = termNumber(b);
  if (x !== null && y !== null) return y - x;
  if (x !== null) return -1;
  if (y !== null) return 1;
  if (a === null || b === null) return a === b ? 0 : a === null ? 1 : -1;
  return a.localeCompare(b, 'de-AT');
}

/** "Winter term 2030/31", "Summer term 2030", or nothing for an unknown format. */
export function termName(term: string | null): string {
  const match = TERM.exec(term ?? '');
  if (!match) return '';
  const year = Number(match[1]);
  return match[2] === 'W'
    ? `Winter term ${year}/${String((year + 1) % 100).padStart(2, '0')}`
    : `Summer term ${year}`;
}
