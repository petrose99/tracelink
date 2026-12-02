import { useEffect, useId, useState } from "react";
import { caseIndex, DEAL_KINDS, loadDealings, type DealFirm, type Dealings as DealAnswer, type DrawNode } from "../data";
import { num } from "../format";
import { graphId } from "../graphSource";

/* "Who else does this party deal with?" (4u), in the inspector of any drawing: from a director, clearing agent, address,
 * party abroad or bank account, every taxpayer it connects to, which already have a case and which do not, and the
 * records behind each tie, so the officer can decide whether one information request should go to several firms. */

const FIRST = 8;

export const dealsWith = (n: DrawNode) => DEAL_KINDS.has(n.kind) && !n.seed;

export function DealingsPanel({ n, me, onDraw, drawn }: { n: DrawNode; me?: string; onDraw?: (a: DealAnswer) => void; drawn?: (id: string) => boolean }) {
  const id = graphId(n.key);
  const [open, setOpen] = useState(false);
  const [a, setA] = useState<DealAnswer | null | "error">(null);
  const [cases, setCases] = useState<Map<string, string> | null>(null);
  const [all, setAll] = useState(false);
  const panel = useId();
  useEffect(() => { setOpen(false); setA(null); setAll(false); }, [id]);
  useEffect(() => {
    if (!open || a) return;
    let live = true;
    Promise.all([loadDealings(id), caseIndex().catch(() => new Map<string, string>())]).then(([x, c]) => {
      if (!live) return;
      setCases(c);
      setA(x.state === "ok" ? x.data : "error");
    });
    return () => { live = false; };
  }, [open, a, id]);
  const caseOf = (f: DealFirm) => f.case ?? cases?.get(f.id) ?? null;
  const firms = a && a !== "error" ? a.firms : [];
  const onCase = firms.filter((f) => caseOf(f)), noCase = firms.filter((f) => !caseOf(f));
  const showN = all ? firms.length : FIRST;
  return (
    <div className="deal stack-sm">
      <button type="button" className="btn" aria-expanded={open} aria-controls={panel} onClick={() => setOpen((o) => !o)}>
        {open ? "Hide who else it deals with" : "Who else does it deal with?"}
      </button>
      {open && (
        <div id={panel} className="stack-sm" aria-live="polite">
          {a === null ? (
            <p className="small muted" role="status">Asking Relate…</p>
          ) : a === "error" ? (
            <p className="small">The graph did not answer this question.</p>
          ) : a.total === 0 ? (
            <p className="small">No taxpayer is linked to {a.this} in the records.</p>
          ) : (
            <>
              <p className="small">
                {a.total === 1 ? "1 taxpayer" : `${num(a.total)} taxpayers`} {a.total === 1 ? "is" : "are"} linked to {a.this}:{" "}
                <strong>{onCase.length} on a case</strong>, {noCase.length} not.
                {a.total > a.shown && ` The ${a.shown} with most records are listed.`}
                {a.capped && " The graph holds more records than were read."}
              </p>
              {onCase.length > 0 && <FirmList title="Already on a case" firms={onCase.slice(0, showN)} caseOf={caseOf} me={me} />}
              {noCase.length > 0 && onCase.length < showN && (
                <FirmList title="No case yet" firms={noCase.slice(0, showN - onCase.length)} caseOf={caseOf} me={me} />
              )}
              {firms.length > FIRST && (
                <button type="button" className="btn ghost" onClick={() => setAll((x) => !x)}>
                  {all ? `Show the first ${FIRST}` : `Show all ${num(firms.length)}`}
                </button>
              )}
              <p className="note-line">
                Each firm is tied to it by its own records: a register entry, a customs entry, a tax return or a payment, as listed. That alone is no finding: it tells you whether one information request could go to several firms.
              </p>
              {onDraw && drawn && firms.every((f) => drawn(f.id)) && <p className="note-line">All of them are already in the drawing.</p>}
              {onDraw && !(drawn && firms.every((f) => drawn(f.id))) && <p className="small"><button type="button" className="btn" onClick={() => onDraw(a)}>Draw {firms.length === 1 ? "this firm" : `these ${Math.min(firms.length, 40)} firms`}</button></p>}
            </>
          )}
        </div>
      )}
    </div>
  );
}

function FirmList({ title, firms, caseOf, me }: { title: string; firms: DealFirm[]; caseOf: (f: DealFirm) => string | null; me?: string }) {
  return (
    <>
      <p className="note-line">{title}</p>
      <ul className="plain small deal-firms">
        {firms.map((f) => {
          const c = caseOf(f);
          return (
            <li key={f.id}>
              {c && c !== me ? <a href={`#/case/${c}`}>{f.name}</a> : <strong>{f.name}</strong>} <span className="mono">{f.id}</span>
              {c ? (c === me ? " · this case" : c !== f.id ? <> · case <span className="mono">{c.split("+").join(" + ")}</span></> : null) : " · no case"}
              <ul className="plain">
                {f.ways.map((w) => (
                  <li key={w.how}>
                    {w.caption}{w.amount != null ? `, ${num(Math.round(w.amount))} XTS` : ""}:{" "}
                    <span className="mono">{w.records.slice(0, 3).join(", ")}</span>
                    {w.count > 3 && <span className="muted"> and {num(w.count - 3)} more</span>}
                  </li>
                ))}
              </ul>
            </li>
          );
        })}
      </ul>
    </>
  );
}
