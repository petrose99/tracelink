/** Closing a case (step 4zv): the same outcomes and rules as tracelink/review.py check_close. An audit is one outcome
 * among others and never the default. */
export const OUTCOMES = {
  "request-sent": "Information request sent",
  "explained": "Explained by records, no further action",
  "review": "Passed on for review",
  "audit": "Passed on for an audit",
} as const;
export type OutcomeKey = keyof typeof OUTCOMES;
export const OUTCOME_KEYS = Object.keys(OUTCOMES) as OutcomeKey[];
export const CLOSE_REASON_MAX = 240;

export interface CloseBody { outcome: string; reason: string; letterSent?: boolean; notes?: Record<string, string>; officer?: string }
export interface Closed {
  at: string; case: string; decision: "close"; outcome: OutcomeKey; outcomeLabel: string; reason: string; officer: string;
  letterSent: boolean; leftOpen: { guessId: string; a: string; b: string; note: string }[];
}

const one = (s: unknown) => String(s ?? "").split(/\s+/).filter(Boolean).join(" ");

/** The close as it would be written, or an Error in plain words. `open`: suggestions still waiting for a decision. */
export function checkClose(ref: string, body: CloseBody, open: { guessId: string; a: string; b: string }[]): Closed {
  if (!(body.outcome in OUTCOMES)) throw new Error(`pick how the case ended: ${Object.values(OUTCOMES).join("; ")}`);
  const reason = one(body.reason);
  if (!reason) throw new Error("give a one-line reason");
  if (reason.length > CLOSE_REASON_MAX) throw new Error(`keep the reason to one line (${CLOSE_REASON_MAX} characters)`);
  const leftOpen = open.map((g) => {
    const note = one(body.notes?.[g.guessId]);
    if (!note) throw new Error(`decide every open suggestion or leave a note on it (${g.guessId} has neither)`);
    if (note.length > CLOSE_REASON_MAX) throw new Error(`keep each note to one line (${CLOSE_REASON_MAX} characters)`);
    return { guessId: g.guessId, a: g.a, b: g.b, note };
  });
  const key = body.outcome as OutcomeKey;
  return { at: new Date().toISOString().replace(/\.\d+Z$/, "Z"), case: ref, decision: "close", outcome: key,
           outcomeLabel: OUTCOMES[key], reason, officer: one(body.officer).slice(0, 60) || "officer on this computer",
           letterSent: body.letterSent === true, leftOpen };
}
