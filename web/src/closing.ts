/** Closing a case (step 4zv): the same outcomes and rules as tracelink/review.py check_close. An audit is one outcome
 * among others and never the default. */
export const OUTCOMES = {
  "request-sent": "Information request sent",
  "explained": "Explained by records, no further action",
  "no-risk": "No risk to address",
  "review": "Passed on for review",
  "audit": "Passed on for an audit",
} as const;
export type OutcomeKey = keyof typeof OUTCOMES;
export const OUTCOME_KEYS = Object.keys(OUTCOMES) as OutcomeKey[];
export const CLOSE_REASON_MAX = 240;

export interface CloseBody { outcome: string; reason: string; notes?: Record<string, string>; officer?: string;
  /** Step pd1: the records of the case opened on the page ("No risk to address" needs one). */
  seen?: string[];
  /** The static site only: the case's letter as kept in this browser (null: the case has no letter to send). The
   * server reads the letter from the case copy. */
  letter?: { state: string } | null }
export interface Closed {
  at: string; case: string; decision: "close"; outcome: OutcomeKey; outcomeLabel: string; reason: string; officer: string;
  letterSent: boolean; leftOpen: { guessId: string; a: string; b: string; note: string }[];
}

const one = (s: unknown) => String(s ?? "").split(/\s+/).filter(Boolean).join(" ");

/** The close as it would be written, or an Error in plain words. `open`: suggestions still waiting for a decision.
 * "Information request sent" needs the case's letter marked sent (4zv letter stage); whether it went out is read from
 * the letter, never ticked. */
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
  const sent = body.letter?.state === "sent";
  if (body.outcome === "request-sent" && !sent)
    throw new Error(body.letter ? "mark the information request as sent first (Next step, the letter)" : "this case has no information request to send; pick another outcome");
  const key = body.outcome as OutcomeKey;
  return { at: new Date().toISOString().replace(/\.\d+Z$/, "Z"), case: ref, decision: "close", outcome: key,
           outcomeLabel: OUTCOMES[key], reason, officer: one(body.officer).slice(0, 60) || "officer on this computer",
           letterSent: sent, leftOpen };
}
