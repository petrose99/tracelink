/**
 * The writing check on the static site (step 4zs): the same rules and the same Cypher as the server (checks.json
 * `writing`, from agent/style.py and agent/procedures/writing-check.cypher), run on a throwaway in-memory Relate graph.
 * Each rule becomes a (:WritingRule) node, each text an (:AgentText) node, and one `=~` query links a text to every
 * rule it breaks. Nothing is blocked or rewritten.
 */
import type { Exec } from "./explorer";

export interface WritingRule { key: string; title: string; pattern: string; reason: string }
export interface WritingConf {
  version: number; rules: WritingRule[]; writeRules: string; writeTexts: string; check: string;
  shown: { query: string; most: string };
}
export interface WritingText { section: string; index: number; body: string }

/** Runs the check on `exec` (a fresh graph the caller frees). Returns the page's `writing` block, or an error. */
export function check(exec: Exec, conf: WritingConf, texts: WritingText[]): [number, Record<string, unknown>] {
  const steps: [string, Record<string, unknown> | null][] = [
    ["CREATE (:StepRun {id: 'alone/0', step: 'deliver'})", null],
    [conf.writeRules, { rules: conf.rules, v: conf.version }],
  ];
  if (texts.length) {
    steps.push([conf.writeTexts, { step: "alone/0", run: "alone", v: conf.version,
      rows: texts.map((t) => ({ ...t, id: `alone/text/${t.section}/${t.index}` })) }]);
  }
  for (const [cy, p] of steps) {
    const e = exec(cy, p);
    if (e.error) return [500, { error: e.error }];
  }
  const got = exec(conf.check, { run: "alone", version: conf.version });
  if (got.error) return [500, { error: got.error }];
  return [200, { version: conf.version, rules: conf.rules.length, texts: texts.length, hits: got.rows,
                 query: conf.shown.query, most: conf.shown.most, alone: true }];
}
