/* The information request draft in the Next step card, and (4zq) its optional section of questions from the case brief.
 * Only a brief made by "Brief me" feeds the letter: an answer to "Ask the agent" (a brief with a question) never does,
 * and only the brief's "What to ask the firm" lines, which passed the fact check (agent/facts.py; removed lines are in
 * `dropped`, never in `ask`). The template letter without a brief is unchanged. */

export interface LetterAsk { question: string; documents: string[]; refs: string[] }
export interface LetterBrief { question: string | null; ask?: LetterAsk[] }
export interface LetterHit { claim?: string | null; calc?: string | null }

/** The brief's guarded questions that may go into the letter: none for an Ask answer or no brief. */
export function briefAsks(b: LetterBrief | null | undefined): LetterAsk[] {
  if (!b || b.question != null) return [];
  return (b.ask ?? []).filter((a) => a.question && a.refs.length > 0);
}

/** The letter body. `asks` are the ticked brief questions (empty = the template letter, exactly as before 4zq). */
export function letterBody(ref: string, hits: LetterHit[], items: string[], due: string, asks: LetterAsk[] = []): string {
  const facts = hits.map((h, i) => `${i + 1}. ${h.claim}\n   ${h.calc}`).join("\n\n");
  const extra = asks.length
    ? "\n\nWe would also like answers to these questions:\n" +
      asks.map((a, i) => [`${i + 1}. ${a.question}`, `   Records concerned: ${a.refs.join(", ")}`, ...a.documents.map((d) => `   - ${d}`)].join("\n")).join("\n")
    : "";
  return (
    `Norvale Revenue Office\nReference: ${ref}\nSubject: Request for information\n\nDear taxpayer,\n\n` +
    "Records we hold raised the questions below. They are questions, not findings: there may be a lawful reason, and we would like to hear it. " +
    "This is a request for facts and documents, before any audit.\n\n" +
    facts +
    `\n\nPlease send by ${due}:\n${items.map((x) => `- ${x}`).join("\n")}` +
    extra +
    "\n\nIf the firms are not related, a short explanation with the documents closes the question.\n\nYours faithfully,\nTax officer"
  );
}
