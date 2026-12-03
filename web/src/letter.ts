/* The information request draft in the Next step card, and (4zq) its optional section of questions from the case brief.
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
export interface LetterHit { claim?: string | null; calc?: string | null }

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

/** The letter body. `asks` are the ticked brief questions (empty = the template letter); a blocked question never goes in. */
export function letterBody(ref: string, hits: LetterHit[], items: string[], due: string, asks: LetterAsk[] = []): string {
  const go = asks.filter((a) => !a.blocked);
  // 4zs: the firm reads the records in plain words (calc), not the office's check name and firm reference (claim).
  const facts = hits.map((h, i) => `${i + 1}. ${h.calc ?? h.claim}`).join("\n\n");
  const extra = go.length
    ? "\n\nPlease also answer these questions:\n" +
      go.map((a, i) => [`${i + 1}. ${a.question}`, `   Records concerned: ${a.refs.join(", ")}`, ...a.documents.map((d) => `   - ${d}`)].join("\n")).join("\n")
    : "";
  return (
    `Norvale Revenue Office\nReference: ${ref}\nSubject: Request for information\n\nDear taxpayer,\n\n` +
    `Please send us the facts and documents listed below by ${due}. ` +
    "Our records raise the questions that follow. They are questions, not findings: there may be a lawful reason, and we would like to hear it. " +
    "This request comes before any audit.\n\n" +
    facts +
    `\n\nWhat to send:\n${items.map((x) => `- ${x}`).join("\n")}` +
    extra +
    "\n\nIf the firms are not related, a short explanation with the documents is enough for us to close the question.\n\nYours faithfully,\nTax officer"
  );
}
