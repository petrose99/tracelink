/* 4zq: the links table under a case drawing. The links the fired checks' proof records show come first, then the rest
 * grouped by link type (each group in the drawing's own order), and at most TABLE_CAP rows until "Show all N links". */

export const TABLE_CAP = 8;

interface Line { label: string; records: string[] }

/** `rows` in the drawing's order; `proof` the fired checks' proof record ids. A fixed order, never a ranking. */
export function caseTableOrder<T extends Line>(rows: T[], proof: ReadonlySet<string>): T[] {
  const used = (e: T) => e.records.some((r) => proof.has(r));
  const first = rows.filter(used), rest = rows.filter((e) => !used(e));
  const types: string[] = [];
  for (const e of rest) if (!types.includes(e.label)) types.push(e.label);
  return [...first, ...types.flatMap((t) => rest.filter((e) => e.label === t))];
}
