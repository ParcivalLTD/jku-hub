import type { Average, CourseStatus, CurriculumModule, Grade, Steop } from './api/types';
import { compareTerms } from './terms';

/** The average and the progress are JKU Hub's own calculations, so they always carry this. */
export const UNOFFICIAL = 'Unofficial, calculated by JKU Hub';

/** At most two decimals: 4.5, 12, 0.75 */
export function formatNumber(value: number): string {
  return Number.isFinite(value) ? String(Math.round(value * 100) / 100) : '?';
}

export function formatEcts(value: number): string {
  return `${formatNumber(value)} ECTS`;
}

/** "1.80", or null when there is nothing to average. */
export function formatAverage(average: Average): string | null {
  return average.value === null || !Number.isFinite(average.value)
    ? null
    : average.value.toFixed(2);
}

export function averageBasis({ count, ects }: Average): string {
  return `${count} ${count === 1 ? 'grade' : 'grades'}, ${formatEcts(ects)}`;
}

export interface TermAverage {
  term: string;
  average: Average;
}

export function sortTermAverages(list: readonly TermAverage[]): TermAverage[] {
  return [...list].sort((a, b) => compareTerms(a.term, b.term));
}

export interface TermGroup {
  /** null: JKU gave no term. */
  term: string | null;
  grades: Grade[];
}

/** By term, newest first. Within a term the API's order (newest first) stays. */
export function groupByTerm(grades: readonly Grade[]): TermGroup[] {
  const groups = new Map<string | null, Grade[]>();
  for (const grade of grades) {
    const group = groups.get(grade.term);
    if (group) group.push(grade);
    else groups.set(grade.term, [grade]);
  }
  return [...groups]
    .map(([term, items]) => ({ term, grades: items }))
    .sort((a, b) => compareTerms(a.term, b.term));
}

/** "Sehr gut (1)", without repeating a short form that says the same. */
export function gradeText(grade: Pick<Grade, 'grade' | 'grade_short'>): string {
  const short = grade.grade_short?.trim();
  if (!short || short.toLowerCase() === grade.grade.trim().toLowerCase()) return grade.grade;
  return grade.grade.trim() ? `${grade.grade} (${short})` : short;
}

/** Why a grade needs a second look; empty for an ordinary one. */
export function gradeNotes(
  grade: Pick<Grade, 'positive' | 'counts_for_average' | 'recognised'>,
): string[] {
  const notes: string[] = [];
  if (!grade.positive) notes.push('Negative');
  if (!grade.counts_for_average) notes.push('Not in the average');
  if (grade.recognised) notes.push('Recognised');
  return notes;
}

// -- progress ---------------------------------------------------------------------------------

/** 0 to 100, or null where a percentage means nothing. */
export function percent(done: number, total: number | null): number | null {
  if (total === null || !Number.isFinite(total) || total <= 0 || !Number.isFinite(done)) {
    return null;
  }
  return Math.min(100, Math.max(0, (done / total) * 100));
}

export function ectsOf(done: number, total: number | null): string {
  return total === null ? formatEcts(done) : `${formatNumber(done)} of ${formatEcts(total)}`;
}

export const COURSE_STATUS_LABEL: Record<CourseStatus, string> = {
  done: 'Done',
  current: 'Current',
  open: 'Open',
};

export function courseStatusLabel(status: string): string {
  return (COURSE_STATUS_LABEL as Record<string, string>)[status] ?? 'Unknown';
}

/** "3 done, 1 current, 2 open" */
export function courseCounts(module: CurriculumModule): string {
  const counts = new Map(Object.keys(COURSE_STATUS_LABEL).map((status) => [status, 0]));
  for (const { status } of module.courses) {
    const key = counts.has(status) ? status : 'unknown';
    counts.set(key, (counts.get(key) ?? 0) + 1);
  }
  return [...counts]
    .filter(([, count]) => count > 0)
    .map(([status, count]) => `${count} ${status}`)
    .join(', ');
}

export function isComplete(module: CurriculumModule): boolean {
  return module.ects_required > 0 && module.ects_done >= module.ects_required;
}

/** What JKU says about the StEOP. The numbers are ECTS (docs/endpoints.md, M14). */
export function steopText({ state, done, required }: Steop): string {
  let amount: string | null = null;
  if (done !== null && required !== null) {
    amount = ectsOf(done, required);
  } else if (done !== null) {
    amount = `${formatEcts(done)} done`;
  } else if (required !== null) {
    amount = `${formatEcts(required)} required`;
  }
  return [state, amount].filter(Boolean).join(' · ') || 'State not known';
}
