import { createContext, useContext, useEffect, useId, useState } from "react";
import {
  OUTCOME_CODES, OUTCOME_SOURCES, loadOutcomes, recordOutcome, today,
  type CaseOutcomes, type GraphAnswer, type Outcome, type OutcomeCode, type OutcomeSource,
} from "../data";
import { Term } from "../components";

/* Outcomes on the case page. On every check that fired and every line of
 * the Relationships drawing the officer records what checking found, in two clicks: the code, then the source used (or
 * "Record" when the code needs none). The date defaults to today; a reason is asked for where the code needs one.
 * "Not found" and "explained" sit beside "confirmed" with the same weight: they are the labels a tax office lacks.
 * The latest outcome reads back on the card; earlier ones are counted, never edited or deleted. This server keeps no
 * ledger, so the block stays quiet. */

interface Ctx {
  /** The case whose outcomes are read and written (a firm), or the members of a group case (read only). */
  ref: string;
  members: string[] | null;
  synthetic: boolean;
  selectedBy: "flagged" | "draw";
  /** null while reading; "off" when the ledger is not connected here or is of the other mode. */
  byRef: Record<string, Outcome[]> | null | "off";
  officer: string | null;
  setFor: (ref: string, data: CaseOutcomes) => void;
}
const OutcomesCtx = createContext<Ctx | null>(null);

function usable(a: GraphAnswer<CaseOutcomes>, synthetic: boolean): a is { state: "ok"; data: CaseOutcomes } {
  // Real and synthetic never mix: a demo-mode ledger beside a real export (or the reverse) is not shown.
  return a.state === "ok" && a.data.ledger && (a.data.mode === "demo") === synthetic;
}

export function OutcomesProvider({ refId, members, synthetic, selectedBy, children }: {
  refId: string; members?: string[] | null; synthetic: boolean; selectedBy?: "flagged" | "draw"; children: React.ReactNode;
}) {
  const [byRef, setByRef] = useState<Ctx["byRef"]>(null);
  const [officer, setOfficer] = useState<string | null>(null);
  const memberKey = (members ?? []).join(",");
  useEffect(() => {
    let live = true;
    setByRef(null);
    const refs = members?.length ? members : [refId];
    Promise.all(refs.map((r) => loadOutcomes(r))).then((as) => {
      if (!live) return;
      if (!as.every((a) => usable(a, synthetic))) return setByRef("off");
      const m: Record<string, Outcome[]> = {};
      as.forEach((a, i) => { m[refs[i]] = (a as { data: CaseOutcomes }).data.outcomes; });
      setOfficer((as[0] as { data: CaseOutcomes }).data.officer ?? null);
      setByRef(m);
    });
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [refId, memberKey, synthetic]);
  const setFor = (ref: string, data: CaseOutcomes) =>
    setByRef((b) => (b && b !== "off" ? { ...b, [ref]: data.outcomes } : b));
  return (
    <OutcomesCtx.Provider value={{ ref: refId, members: members?.length ? members : null, synthetic, selectedBy: selectedBy ?? "flagged", byRef, officer, setFor }}>
      {children}
    </OutcomesCtx.Provider>
  );
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
export function dayText(iso: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso);
  return m ? `${Number(m[3])} ${MONTHS[Number(m[2]) - 1]} ${m[1]}` : iso;
}
const sourceText = (s: OutcomeSource[]) => s.map((x) => OUTCOME_SOURCES.find((o) => o.source === x)?.label ?? x).join(", ");

/** One recorded outcome in words: code, reason, source, date, who. */
function OutcomeLine({ o }: { o: Outcome }) {
  return (
    <>
      <strong>{o.codeLabel}</strong>
      {o.reason && <>: {o.reason}</>}
      {o.sources.length > 0 && <> · {sourceText(o.sources)}</>}
      {" "}· checked {dayText(o.checked)} · {o.scripted ? "simulated answer" : `by ${o.officer}`}
      {o.selected === "draw" && <> · <Term t="Random draw">random draw</Term></>}
      {o.earlier > 0 && <span className="muted"> · {o.earlier === 1 ? "1 earlier outcome" : `${o.earlier} earlier outcomes`}</span>}
    </>
  );
}

/** The outcome block at the foot of a hit card or a line's detail. `what` names the subject for screen readers. */
export function OutcomeBlock({ kind, subject, what }: { kind: "check" | "link"; subject: string; what: string }) {
  const ctx = useContext(OutcomesCtx);
  if (!ctx || ctx.byRef === "off") return null;
  if (ctx.byRef === null) return <p className="note-line" role="status">Reading outcomes…</p>;
  if (ctx.members) {
    // A group case: each firm answers for itself, so outcomes are recorded on each member's own case.
    const rows = ctx.members.map((m) => ({ m, o: (ctx.byRef as Record<string, Outcome[]>)[m]?.find((x) => x.kind === kind && x.subject === subject) }));
    return (
      <div className="outcome stack-sm">
        <h4>Outcomes</h4>
        <ul className="plain small">
          {rows.map(({ m, o }) => (
            <li key={m}>
              <a className="mono" href={`#/case/${m}`}>{m}</a>: {o ? <OutcomeLine o={o} /> : <span className="muted">none recorded yet</span>}
            </li>
          ))}
        </ul>
        <p className="note-line">Each firm answers for itself: record an outcome on the firm's own case.</p>
      </div>
    );
  }
  const latest = ctx.byRef[ctx.ref]?.find((x) => x.kind === kind && x.subject === subject) ?? null;
  return <OutcomeForm ctx={ctx} kind={kind} subject={subject} what={what} latest={latest} />;
}

function OutcomeForm({ ctx, kind, subject, what, latest }: { ctx: Ctx; kind: "check" | "link"; subject: string; what: string; latest: Outcome | null }) {
  const id = useId();
  const [open, setOpen] = useState(false);
  const [code, setCode] = useState<OutcomeCode | null>(null);
  const [reason, setReason] = useState("");
  const [checked, setChecked] = useState(today);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const spec = OUTCOME_CODES.find((c) => c.code === code) ?? null;
  const showCodes = !latest || open;

  const reset = () => { setCode(null); setReason(""); setChecked(today()); };
  const save = async (sources: OutcomeSource[]) => {
    if (!spec) return;
    if (spec.reason && !reason.trim()) {
      setMsg({ ok: false, text: spec.code === "explained" ? "Write the lawful reason first." : "Write why it could not be checked first." });
      return;
    }
    setBusy(true);
    setMsg(null);
    const r = await recordOutcome(ctx.ref, {
      kind, subject, code: spec.code, reason: spec.reason ? reason.trim() : null, sources, checked, selected: ctx.selectedBy,
    });
    setBusy(false);
    if (!r.ok) return setMsg({ ok: false, text: `Not recorded: ${r.message}.` });
    ctx.setFor(ctx.ref, r.data);
    reset();
    setOpen(false);
    setMsg({ ok: true, text: `Recorded: ${spec.label.toLowerCase()}.` });
  };

  return (
    <div className="outcome stack-sm" role="group" aria-labelledby={`${id}-h`}>
      <h4 id={`${id}-h`}><Term t="Outcome">Outcome</Term><span className="sr-only"> for {what}</span></h4>
      {latest ? (
        <p className="small"><OutcomeLine o={latest} /></p>
      ) : (
        <p className="small muted">None recorded yet. What did checking find?</p>
      )}
      {latest && !open && (
        <p>
          <button type="button" className="btn" onClick={() => { setOpen(true); setMsg(null); }}>
            Record a new outcome<span className="sr-only"> for {what}</span>
          </button>
        </p>
      )}
      {showCodes && (
        <>
          <div className="outcome-codes" role="group" aria-label={`What checking found for ${what}`}>
            {OUTCOME_CODES.map((c) => (
              <button key={c.code} type="button" aria-pressed={code === c.code} onClick={() => { setCode(code === c.code ? null : c.code); setMsg(null); }}>
                {c.label}
              </button>
            ))}
          </div>
          {spec && (
            <div className="outcome-step stack-sm">
              {spec.reason && (
                <label className="field">
                  {spec.code === "explained" ? "The lawful reason" : "Why it could not be checked"}
                  <textarea rows={2} maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)} />
                </label>
              )}
              <label className="field outcome-date">
                Date checked
                <input type="date" value={checked} max={today()} min="2000-01-01" required onChange={(e) => setChecked(e.target.value)} />
              </label>
              {spec.source ? (
                <div className="stack-sm" style={{ gap: 4 }}>
                  <p className="small" id={`${id}-src`}>Which source showed it? Choosing one records the outcome.</p>
                  <div className="outcome-sources" role="group" aria-labelledby={`${id}-src`}>
                    {OUTCOME_SOURCES.map((s) => (
                      <button key={s.source} type="button" className="btn" disabled={busy} onClick={() => save([s.source])}>
                        {s.label}
                      </button>
                    ))}
                  </div>
                </div>
              ) : (
                <p>
                  <button type="button" className="btn" disabled={busy} onClick={() => save([])}>
                    Record: {spec.label.toLowerCase()}
                  </button>
                </p>
              )}
            </div>
          )}
          {(code || latest) && (
            <p className="small">
              <button type="button" className="linkish" onClick={() => { reset(); setOpen(false); setMsg(null); }}>Cancel</button>
            </p>
          )}
          <p className="note-line">
            {ctx.synthetic
              ? "Practice: recorded in this made-up world's own ledger."
              : "Recorded in the outcomes ledger on this machine, with your name and the date; nothing is sent."}
            {ctx.selectedBy === "draw" ? " This case came from the random draw." : ""}
          </p>
        </>
      )}
      <p className={msg ? (msg.ok ? "small" : "small outcome-err") : "sr-only"} role="status" aria-live="polite">{msg?.text ?? ""}</p>
    </div>
  );
}
