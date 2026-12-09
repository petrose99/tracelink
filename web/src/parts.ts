import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { CASE_CLOSED, caseCopy } from "./data";
import { isStaticSite } from "./relate/client";
import { asHeader, personName } from "./staff";

/** One case, two parts (step pd1, two-part-case-ux.md): Prepare judges the possible links and hands the case over;
 * Decide asks "Is there a risk to address?", then the letter and the close. The server keeps the part on the case
 * copy; this file reads it and asks for moves. A copy made before pd1, and for now the static site, has no part:
 * the page then shows no strip and works as before. */

export type PartName = "prepare" | "decide";
export interface PartWhy { check?: string; kind: "ok" | "few" | "lawful" | "noblind" | "guess" | string; strip: string; line: string }
export interface PartMove { action: string; at: string; officer: string | null; from?: string; to?: string; reason?: string; wrong?: string; why?: string[]; madeBy?: string }
export interface PartJudged { guessId: string; kind: string; a: string; b: string; aName?: string; bName?: string; status: string;
  decisionReason?: string; decidedBy?: string; decidedAt?: string; sentBackReason?: string; refs?: string[];
  /** What the nine checks find with it, on this case's copy (the real finding, not a what-if, once accepted). */
  adds?: boolean;
  /** The checks that accepted link makes fire on this case's copy (R4, …). */
  addsChecks?: string[] }
export interface PartState {
  ref: string;
  copy: "none" | "open" | "sealed";
  part: PartName | null;
  route?: { part: PartName; run?: string; why: PartWhy[]; checks?: string[] } | null;
  prepared?: { by: string; at: string; wrong: string; leftOpen: string[] } | null;
  sentBack?: { by: string; at: string; reason: string; guessId: string | null } | null;
  firstLook?: { answer: string; by: string; at: string } | null;
  /** §6: accepted links whose records changed in the office since the hand-over ("Get changes" / "Pull them in"). */
  newLook?: Record<string, { records: string[]; at: string }>;
  judged?: PartJudged[];
  open?: string[];
  toJudge?: number | null;
  moves?: PartMove[];
  closed?: { outcome: string; outcomeLabel: string; at: string; officer: string } | null;
  officer?: string;
  nothingToJudge?: boolean;
}

export type PartAction =
  | { action: "handover"; wrong: string }
  | { action: "sendback"; reason: string; guessId?: string }
  | { action: "agent" }
  | { action: "firstlook"; seen: string[] };

export type PartResult = { ok: true; data: PartState } | { ok: false; message: string };

/** `GET /api/case/<ref>/part`. Null on the static site or when the server has no parts. */
export async function casePart(ref: string): Promise<PartState | null> {
  if (isStaticSite || !ref) return null;
  try {
    const res = await fetch(`api/case/${encodeURIComponent(ref)}/part`, { cache: "no-store" });
    if (!res.ok) return null;
    const b = (await res.json()) as PartState;
    return b && "part" in b ? b : null;
  } catch {
    return null;
  }
}

/** `POST /api/case/<ref>/part`: one move between the parts. */
export async function movePart(ref: string, body: PartAction): Promise<PartResult> {
  const res = await fetch(`api/case/${encodeURIComponent(ref)}/part`, {
    method: "POST", cache: "no-store", headers: { "Content-Type": "application/json", ...asHeader() }, body: JSON.stringify(body),
  }).catch(() => null);
  const b = res ? ((await res.json().catch(() => null)) as (PartState & { error?: string }) | null) : null;
  if (res?.ok && b) return { ok: true, data: b };
  return { ok: false, message: b?.error ?? "The server did not answer. Is python server.py running?" };
}

/** The person a record names ("Ana Lind, analyst"); "you" for this computer's default before step ro1. */
export const who = personName;
export const whoCap = (name: string | null | undefined) => { const w = who(name); return w === "you" ? "You" : w; };

export function whenShort(iso: string | null | undefined): string {
  if (!iso) return "";
  const d = new Date(iso);
  return `${d.toLocaleDateString("en-GB", { day: "numeric", month: "short" })}, ${d.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" })}`;
}

const SEEN_KEY = (firm: string) => `tracelink.seen.${firm}`;
function loadSeen(firm: string): string[] {
  try { return JSON.parse(sessionStorage.getItem(SEEN_KEY(firm)) ?? "[]") as string[]; } catch { return []; }
}

export interface PartCtxValue {
  firm: string;
  st: PartState | null;
  /** False until the first read of the part answered (null or not): Next step waits for it, so it never flashes on
   * a case whose first question is still unanswered. */
  loaded: boolean;
  /** The part on screen: `?part=` when given, else the part the case is in. */
  view: PartName | null;
  /** The records of the case the officer opened on this page (kept for this browser tab). */
  seen: string[];
  markSeen: (rec: string) => void;
  move: (body: PartAction) => Promise<PartResult>;
  reload: () => void;
  /** The polite status line under the strip ("Handed over. The case is in Decide."). */
  said: string;
  say: (t: string) => void;
}

export function usePartState(firm: string, asked: string | null): PartCtxValue {
  const [st, setSt] = useState<PartState | null>(null);
  const [loadedFor, setLoadedFor] = useState<string | null>(null);
  const [seen, setSeen] = useState<string[]>(() => loadSeen(firm));
  const [said, say] = useState("");
  const reload = useCallback(() => { casePart(firm).then(setSt); }, [firm]);
  useEffect(() => {
    let live = true;
    setSt(null);
    setSeen(loadSeen(firm));
    say("");
    // The page opens the copy as it loads (caseClosed.ts); if this asks first, open it here too (opening twice keeps
    // one copy), so the case has its part.
    casePart(firm).then(async (s) => {
      if (s && s.copy === "none" && (await caseCopy(firm, "open")).ok) s = await casePart(firm);
      if (live) { setSt(s); setLoadedFor(firm); }
    }, () => { if (live) setLoadedFor(firm); });
    const again = (e: Event) => { if ((e as CustomEvent).detail === firm) casePart(firm).then((s) => { if (live) setSt(s); }); };
    window.addEventListener(CASE_CLOSED, again);
    return () => { live = false; window.removeEventListener(CASE_CLOSED, again); };
  }, [firm]);
  const markSeen = useCallback((rec: string) => {
    setSeen((s) => {
      if (s.includes(rec)) return s;
      const n = [...s, rec];
      try { sessionStorage.setItem(SEEN_KEY(firm), JSON.stringify(n)); } catch { /* private mode: kept on the page only */ }
      return n;
    });
  }, [firm]);
  const move = useCallback(async (body: PartAction) => {
    const r = await movePart(firm, body);
    if (r.ok) setSt(r.data);
    return r;
  }, [firm]);
  const part = st?.part ?? null;
  const view = part && (asked === "prepare" || asked === "decide") ? asked : part;
  // Keyed to the firm: on the first render after the case changes, the old case's answer does not count.
  const loaded = !!firm && loadedFor === firm;
  return { firm, st, loaded, view, seen, markSeen, move, reload, said, say };
}

export const PartCtx = createContext<PartCtxValue | null>(null);
export const usePart = () => useContext(PartCtx);

/** The checks that fire on this case's copy only because of links accepted in Prepare (none before a judgment).
 * The worklist ran on the office's records before them, so the page says both, never "no check fired" alone. */
export function copyFires(st: PartState | null | undefined): string[] {
  const out = new Set<string>();
  for (const j of st?.judged ?? []) if (j.status === "accepted" && j.adds) (j.addsChecks ?? []).forEach((c) => out.add(c));
  return [...out].sort();
}

/** "R4", "R4 and R7", "R2, R4 and R7". */
export function andWords(xs: string[]): string {
  return xs.length < 2 ? xs.join("") : `${xs.slice(0, -1).join(", ")} and ${xs[xs.length - 1]}`;
}
