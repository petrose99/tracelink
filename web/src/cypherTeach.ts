import teach from "./cypherTeach.json";
import type { ExpandFilter } from "./data";

/* The Cypher box's teaching content and the "Show the query" templates (map #147, owner 1 Dec 2026). The words and
 * the templates live in cypherTeach.json, one source for this page and the API tests
 * (deploy/nornicdb/tests/test_cypherbox.py runs every template and practice answer against the demo world). */

export interface Starter { title: string; finds: string; tryHint: string; tryQuery: string; query: string; rows: number; table: boolean }
export interface CheatLine { code: string; means: string; example: string }
export interface Exercise { task: string; hint: string; answer: string; rows: number; result: string }

export const STARTERS: Starter[] = teach.starters;
export const CHEAT: CheatLine[] = teach.cheat;
export const KIND_MEANS: Record<string, string> = teach.kinds;
export const TYPE_MEANS: Record<string, string> = teach.types;
export const PRACTICE: Exercise[] = teach.practice;
const T = teach.templates;
const FAMILY_TYPES: Record<string, string[]> = teach.families;

/** The same limit as a double-click expand (graphview.EXPAND_LIMIT). */
export const EXPAND_LIMIT = 25;

const q = (s: string) => s.replace(/\\/g, "\\\\").replace(/'/g, "\\'");
const fill = (tpl: string, v: Record<string, string | number>) => tpl.replace(/\{(\w+)\}/g, (m, k: string) => (k in v ? String(v[k]) : m));

/** A search pick: the one dot. */
export const queryForPick = (id: string) => fill(T.pick, { id: q(id) });

/** A double-click expand, an "Expand by" type and direction, or a side-panel source (family). */
export function queryForExpand(id: string, f?: ExpandFilter): string {
  const limit = f?.limit ?? EXPAND_LIMIT;
  const types = f?.type ? f.type.split(",") : f?.family ? FAMILY_TYPES[f.family] ?? [] : [];
  if (!types.length) return fill(T.expand, { id: q(id), limit });
  return fill(T.expandBy, {
    id: q(id), limit, types: types.join("|"),
    left: f?.dir === "in" ? "<-" : "-", right: f?.dir === "out" ? "->" : "-",
  });
}

/** A shortest path: the same dots in the same order, any line between each pair. */
export function queryForPath(ids: string[]): string {
  const names = "abcdefgh";
  const steps = ids.map((id, i) => fill(T.pathStep, { name: names[i] ?? `n${i}`, id: q(id) })).join("--");
  return fill(T.path, { steps });
}
