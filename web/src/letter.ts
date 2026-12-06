/* The case brief's questions that may go into the information request (4zq; the letter itself: letterStage.ts).
 * Only a brief made by "Brief me" feeds the letter: an answer to "Ask the agent" (a brief with a question) never does,
 * and only the brief's "What to ask the firm" lines, which passed the fact check (agent/facts.py; removed lines are in
 * `dropped`, never in `ask`). The template letter without a brief is unchanged.
 * 4zs: the letter leaves the office, so each brief question carries the writing-rule hits Relate found on it (the
 * brief's trace.writing, section "ask"). A question that judges the firm (rule "judges") cannot be ticked into the
 * letter; other hits are shown beside the question and the officer decides. */

export interface LetterMark { rule: string; title: string; reason: string }
export interface LetterAsk { question: string; documents: string[]; refs: string[]; marks?: LetterMark[]; blocked?: boolean }
export interface LetterBrief {
  question: string | null; ask?: LetterAsk[];
  trace?: { writing?: { hits: (LetterMark & { section: string; index: number })[] } | null } | null;
}

/** The writing rule that keeps a question out of the letter: the letter stays neutral. */
export const LETTER_BLOCKS = "judges";

/** The brief's guarded questions that may go into the letter, each with its writing marks: none for an Ask answer or no brief. */
export function briefAsks(b: LetterBrief | null | undefined): LetterAsk[] {
  if (!b || b.question != null) return [];
  const hits = b.trace?.writing?.hits ?? [];
  return (b.ask ?? [])
    .map((a, i) => {
      const marks = hits.filter((h) => h.section === "ask" && h.index === i).map(({ rule, title, reason }) => ({ rule, title, reason }));
      return { ...a, marks, blocked: marks.some((m) => m.rule === LETTER_BLOCKS) };
    })
    .filter((a) => a.question && a.refs.length > 0);
}
