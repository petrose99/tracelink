import { useEffect, useRef, useState } from "react";
import { caseGuesses, type CaseGuess, type CaseGuesses, type GuessRecord, type RuledPair } from "../data";
import { usePart, whenShort, who } from "../parts";
import { ASK_KEY, GuessesCard, recWords } from "./GuessesCard";

/** Step pd1 part 2b (two-part-case-ux.md §4–§5): Decide's "Judged before hand-over". The officer reads what someone
 * else judged before reading anything built on it: each accepted or rejected link as a signed line, what it changed,
 * the records it rests on, and Send back. What Prepare left open sits in one closed fold, read-only. */

const ONE: Record<string, string> = { Person: "person", Taxpayer: "firm", ForeignParty: "party abroad" };
const TWO: Record<string, string> = { Person: "people", Taxpayer: "firms", ForeignParty: "parties abroad" };
const kindOfId = (id: string) => id.startsWith("NV-T-") ? "Taxpayer" : id.startsWith("NV-P-") ? "Person" : "ForeignParty";
const VERB: Record<string, [string, string]> = {
  DIRECTS: ["is a director of", "is not a director of"], OWNS: ["owns part of", "does not own part of"],
  HOLDS: ["holds", "does not hold"], LOCATED_AT: ["is at", "is not at"],
};
const pairKey = (a: string, b: string) => [a, b].sort().join("|");
const names = (xs: string[]) => xs.length <= 1 ? xs.join("") : `${xs.slice(0, -1).join(", ")} and ${xs[xs.length - 1]}`;

/** "Rosa Reyes and R. Reyes are one person" / "… are two people" / "Ana Moss is a director of Cobalt Foods". */
export function judgedLine(g: Pick<CaseGuess, "kind" | "type" | "a" | "b" | "aName" | "bName" | "status">): string {
  const a = g.aName ?? g.a, b = g.bName ?? g.b;
  const yes = g.status === "accepted";
  if (g.kind === "same") {
    const k = kindOfId(g.a);
    return yes ? `${a} and ${b} are one ${ONE[k]}` : `${a} and ${b} are two ${TWO[k]}`;
  }
  const v = VERB[g.type ?? ""] ?? ["is linked to", "is not linked to"];
  return `${a} ${yes ? v[0] : v[1]} ${b}`;
}

/** What an accepted link changed, as real findings: "With it, R4 raises Heron Electrics and Cobalt Foods." */
export function changedLine(g: Pick<CaseGuess, "status" | "whatIf">): string {
  if (g.status !== "accepted") return "Ruled out: the checks do not use it.";
  const w = g.whatIf;
  if (!w || (!w.added.length && !w.gone.length)) return "With it, the checks find the same as without it.";
  const parts = [
    ...w.added.map((f) => `${f.check} raises ${names(f.names.length ? f.names : f.members)}`),
    ...w.gone.map((f) => `${f.check} no longer raises ${names(f.names.length ? f.names : f.members)}`),
  ];
  return `With it, ${names(parts)} on this case's copy.`;
}

/** The in-place Send back form (§5): one required line, then the whole case returns to Prepare. */
function SendBack({ guessId, label, onDone, onCancel }: { guessId?: string; label: string; onDone: () => void; onCancel: () => void }) {
  const pc = usePart();
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const box = useRef<HTMLInputElement>(null);
  useEffect(() => { box.current?.focus(); }, []);
  const id = `sendback-${guessId ?? "case"}`;
  const ready = !!reason.trim() && !busy;
  const go = async () => {
    if (!pc) return;
    setBusy(true); setErr(null);
    const r = await pc.move({ action: "sendback", reason, ...(guessId ? { guessId } : {}) });
    setBusy(false);
    if (!r.ok) { setErr(r.message); return; }
    onDone();
  };
  return (
    <form className="stack-sm send-back" onSubmit={(e) => { e.preventDefault(); if (ready) void go(); }} aria-label={label}>
      {guessId && <p className="small">This returns the whole case to Prepare, with this link open to be judged again.</p>}
      <label htmlFor={id} className="small"><strong>Why send it back? (required)</strong></label>
      <input id={id} ref={box} type="text" value={reason} maxLength={240} onChange={(e) => setReason(e.target.value)} disabled={busy}
        placeholder="e.g. the other entry gives a different date of birth" />
      <div className="row">
        <button type="submit" className="btn primary" disabled={!ready} aria-describedby={reason.trim() ? undefined : `${id}-why`}>{busy ? "Sending back…" : "Send back to Prepare"}</button>
        <button type="button" className="btn" onClick={onCancel} disabled={busy}>Cancel</button>
        {!reason.trim() && <span id={`${id}-why`} className="small muted">Say why it goes back.</span>}
      </div>
      {err && <p className="small" role="alert">The case was not sent back: {err}</p>}
    </form>
  );
}

/** One signed judgment: who and when with their reason, "This holds for every case", what it changed, the records
 * it rests on, Send back. */
function Judgment({ g, records, onSent }: { g: CaseGuess; records: Record<string, GuessRecord>; onSent: () => void }) {
  const pc = usePart();
  const [sending, setSending] = useState(false);
  const btn = useRef<HTMLButtonElement>(null);
  const accepted = g.status === "accepted";
  const look = pc?.st?.newLook?.[g.guessId];
  return (
    <li className={`guess-decided judged ${g.status}${look ? " new-look" : ""}`}>
      <p className="judged-title"><strong>{judgedLine(g)}</strong></p>
      {look && (
        <p className="small new-look-line">
          <strong>Needs a new look:</strong> {look.records.length === 1 ? "the record " : "the records "}
          {look.records.map((r, i) => <span key={r}>{i ? (i === look.records.length - 1 ? " and " : ", ") : ""}{records[r] ? <>{recWords(records[r])} <span className="mono muted">({r})</span></> : <span className="mono">{r}</span>}</span>)}
          {" "}changed in the office since the hand-over. Send it back so Prepare judges it again.
        </p>
      )}
      <p className="small">{accepted ? "Accepted" : "Rejected"} by {who(g.decidedBy)}, {whenShort(g.decidedAt)}: “{g.decisionReason}”</p>
      {/* A rejection is carried into every case copy (review/carry.cypher); an acceptance stays on this case. */}
      {g.kind === "same" && !accepted && <p className="small">This holds for every case: record matching does not list the pair again anywhere.</p>}
      <p className="small">{changedLine(g)}</p>
      <details className="fold" onToggle={(e) => { if ((e.target as HTMLDetailsElement).open) g.refs.forEach((r) => pc?.markSeen(r)); }}>
        <summary className="small">Rests on {g.refs.length === 1 ? "1 record" : `${g.refs.length} records`}</summary>
        <ul className="plain small stack-sm">
          {g.refs.map((r) => <li key={r}><span className="mono">{r}</span> {recWords(records[r])}</li>)}
        </ul>
      </details>
      {accepted && !sending && (
        <div className="row"><button ref={btn} type="button" className="btn" onClick={() => setSending(true)}>Send back</button></div>
      )}
      {sending && <SendBack guessId={g.guessId} label={`Send back: ${judgedLine(g)}`} onDone={onSent}
        onCancel={() => { setSending(false); setTimeout(() => btn.current?.focus(), 0); }} />}
    </li>
  );
}

/** §5: asking the agent from Decide first returns the case to Prepare (one confirmation); Prepare's card then asks. */
function AskFromDecide({ firm }: { firm: string }) {
  const pc = usePart();
  const [confirm, setConfirm] = useState(false);
  const [moving, setMoving] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const btn = useRef<HTMLButtonElement>(null);
  const go = async () => {
    if (!pc) return;
    setMoving(true); setErr(null);
    const r = await pc.move({ action: "agent" });
    setMoving(false);
    if (!r.ok) { setErr(r.message); return; }
    try { sessionStorage.setItem(ASK_KEY(firm), "1"); } catch { /* the officer presses Ask in Prepare instead */ }
    pc.say("Returned to Prepare. The AI agent is reading the case copy.");
    history.replaceState(null, "", location.hash.replace(/\?.*$/, ""));
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  };
  if (!confirm) return <button ref={btn} type="button" className="rec-open small" onClick={() => setConfirm(true)}>Ask the AI agent for missing links</button>;
  return (
    <div className="stack-sm agent-return" role="group" aria-label="Return to Prepare and ask">
      <p className="small">This returns the case to Prepare, so its suggestions are judged before the officer acts.</p>
      <div className="row">
        <button type="button" className="btn primary" onClick={go} disabled={moving} autoFocus>{moving ? "Returning…" : "Return to Prepare and ask"}</button>
        <button type="button" className="btn" onClick={() => { setConfirm(false); setTimeout(() => btn.current?.focus(), 0); }} disabled={moving}>Cancel</button>
      </div>
      {err && <p className="small" role="alert">{err}</p>}
    </div>
  );
}

/** A pair judged on another case: shown here, never applied without this line. */
function Elsewhere({ r }: { r: RuledPair }) {
  const k = r.kind || kindOfId(r.a);
  return (
    <li className="small">
      Judged on <a className="mono" href={`#/case/${r.case}`}>{r.case}</a>{r.at ? `, ${whenShort(r.at)}` : ""}: {r.aName ?? r.a} and {r.bName ?? r.b} are two {TWO[k] ?? "parties"}.
      {r.reason ? ` “${r.reason}”` : ""} Record matching does not list the pair again.
    </li>
  );
}

export function JudgedCard({ firm, caseRef }: { firm: string; caseRef: string }) {
  const pc = usePart();
  const [d, setD] = useState<CaseGuesses | null>(null);
  const [whole, setWhole] = useState(false);
  const quiet = useRef<HTMLButtonElement>(null);
  const moves = pc?.st?.moves?.length ?? 0;
  useEffect(() => {
    let live = true;
    caseGuesses(firm).then((r) => { if (live && r.ok) setD(r.data); });
    return () => { live = false; };
  }, [firm, moves]);
  if (!pc?.st || pc.st.copy !== "open" || pc.st.part !== "decide" || pc.view !== "decide" || !d) return null;
  const gs = d.guesses ?? [];
  const judged = gs.filter((g) => g.status === "accepted" || g.status === "rejected");
  const here = new Set(judged.filter((g) => g.kind === "same").map((g) => pairKey(g.a, g.b)));
  const elsewhere = (d.matches?.ruled ?? []).filter((r) => r.case && r.case !== firm && !here.has(pairKey(r.a, r.b)));
  const changes = (w?: CaseGuess["whatIf"] | null) => !!w && (w.added.length > 0 || w.gone.length > 0);
  const openGs = gs.filter((g) => g.status === "proposed").length;
  const openRows = (d.matches?.rows ?? []).filter((m) => !m.guessId && changes(m.whatIf)).length;
  const open = openGs + openRows;
  if (!judged.length && !elsewhere.length && !open) return null;
  const p = pc.st.prepared;
  const sent = () => {
    pc.say("Sent back. The case is in Prepare.");
    if (location.hash !== `#/case/${caseRef}`) history.replaceState(null, "", `#/case/${caseRef}`);
    window.dispatchEvent(new HashChangeEvent("hashchange"));
    setTimeout(() => document.getElementById("part-link-prepare")?.focus(), 0);
  };
  return (
    <section className="card stack-sm judged-card" aria-labelledby="judged-h">
      <h2 id="judged-h" style={{ fontSize: 20 }}>Judged before hand-over</h2>
      {p && <p className="small">Prepared by {who(p.by)}, {whenShort(p.at)}. What would show this is wrong: “{p.wrong}”</p>}
      {judged.length > 0 ? (
        <ul className="plain stack-sm" aria-label="Judgments">
          {judged.map((g) => <Judgment key={g.guessId} g={g} records={d.records ?? {}} onSent={sent} />)}
        </ul>
      ) : <p className="small muted">Nothing was accepted or rejected on this case before the hand-over.</p>}
      {elsewhere.length > 0 && (
        <ul className="plain stack-sm" aria-label="Judged on another case">
          {elsewhere.map((r) => <Elsewhere key={pairKey(r.a, r.b)} r={r} />)}
        </ul>
      )}
      {open > 0 && (
        <details className="fold not-judged">
          <summary className="small">
            Not yet judged: {open === 1 ? "1 item" : `${open} items`}. None of it is drawn, in the brief or in a letter.
          </summary>
          <GuessesCard firm={firm} judging={false} agentHere={false} />
        </details>
      )}
      {!whole ? (
        <div className="row">
          <button ref={quiet} type="button" className="rec-open small" onClick={() => setWhole(true)}>Send the case back to Prepare</button>
          <AskFromDecide firm={firm} />
        </div>
      ) : (
        <SendBack label="Send the case back to Prepare" onDone={sent} onCancel={() => { setWhole(false); setTimeout(() => quiet.current?.focus(), 0); }} />
      )}
      <p className="note-line">Sending back returns the whole case to Prepare and is one line in the review ledger.</p>
    </section>
  );
}
