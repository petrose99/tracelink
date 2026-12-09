import { useRef, useState } from "react";
import type { Hit } from "../data";
import { andWords, copyFires, usePart, whenShort, who, whoCap, type PartState } from "../parts";
import { CloseCase } from "./CloseCase";
import { useCaseClosed } from "../caseClosed";
import { isStaticSite } from "../relate/client";
import { useRole } from "../staff";

/** Step pd1 (two-part-case-ux.md §2–§4, §11.4): the part strip, Hand over in Prepare, and Decide's first question. */

const day = (iso: string) => new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short" });

/** The two lines of the strip, as §2's table. */
export function stripLines(st: PartState): { prepare: string; decide: string } {
  const closed = st.copy === "sealed" && st.closed;
  const handed = st.prepared ? `Handed over by ${who(st.prepared.by)}, ${whenShort(st.prepared.at)}` : null;
  const nothing = st.route?.part === "decide" && !(st.route?.why ?? []).length;
  let prepare: string;
  if (st.part === "prepare" && !closed) {
    if (st.sentBack) prepare = `Sent back by ${who(st.sentBack.by)}, ${whenShort(st.sentBack.at)}: “${st.sentBack.reason}”`;
    else {
      const n = st.toJudge ?? 0;
      const left = n === 0 ? "nothing left to judge" : `${n} left to judge`;
      const check = (st.route?.why ?? []).find((w) => w.kind !== "guess");
      prepare = check ? `${check.strip.replace(/\.$/, "")} · ${left}` : `Judge the possible links · ${left}`;
    }
  } else prepare = handed ?? (nothing ? "Nothing to judge: opened in Decide" : "Not used on this case");
  let decide: string;
  if (closed) decide = `Closed ${day(st.closed!.at)}: ${st.closed!.outcomeLabel} · Sealed`;
  else if (st.part === "prepare") decide = st.sentBack ? "Waiting for Prepare" : "Ask the firm, record the outcome · Not started";
  else {
    const n = Object.keys(st.newLook ?? {}).length;
    decide = n ? `${n === 1 ? "1 judgment needs" : `${n} judgments need`} a new look · Open` : "Ask the firm, record the outcome · Open";
  }
  return { prepare, decide };
}

/** "Case parts": two links under the case title. The part the case is in carries the signal wash and
 * aria-current="step"; the other can always be viewed, read-only. */
export function PartStrip({ caseRef }: { caseRef: string }) {
  const pc = usePart();
  const closing = useCaseClosed();
  const role = useRole();
  // pd1 part 3b: the no-install demo keeps no parts; it says so once, where the strip would be.
  if (isStaticSite && !closing?.sealed)
    return <p className="note-line part-off">On the full app a case has two parts, Prepare and Decide; this demo
      opens every case at Decide. Run <code>python server.py</code> to see both.</p>;
  if (!pc?.st?.part) return null;
  const st = pc.st;
  const lines = stripLines(st);
  const now = st.copy === "sealed" ? null : st.part;
  const item = (p: "prepare" | "decide", n: number, label: string, line: string) => (
    <li>
      <a id={`part-link-${p}`} href={`#/case/${caseRef}?part=${p}`} className={`part-link${pc.view === p && now ? " viewing" : ""}`}
        aria-current={now === p ? "step" : undefined}>
        <span className="part-name"><span className="part-n" aria-hidden="true">{n}</span> {label}{now === p && <span className="sr-only"> (the case is here)</span>}</span>
        <span className="part-line">{line}</span>
      </a>
    </li>
  );
  return (
    <>
      <nav className="part-strip" aria-label="Case parts">
        <ol>
          {item("prepare", 1, "Prepare", lines.prepare)}
          {item("decide", 2, "Decide", lines.decide)}
        </ol>
      </nav>
      <p className="sr-only" role="status" aria-live="polite">{pc.said}</p>
      {/* pd1 part 3b: on a phone Hand over sits far below; with nothing left to judge the strip points to it. */}
      {now === "prepare" && pc.view === "prepare" && st.copy === "open" && !st.sentBack && (st.toJudge ?? 0) === 0 && role === "analyst" && (
        <p className="small part-viewing">Next:{" "}
          <button type="button" className="linkish" onClick={() => {
            document.getElementById("handover-h")?.scrollIntoView({ block: "start" });
            document.getElementById("handover-wrong")?.focus({ preventScroll: true });
          }}>hand over to Decide</button>
        </p>
      )}
      {now && pc.view && pc.view !== now && (
        <p className="small part-viewing">
          You are looking at {pc.view === "prepare" ? "Prepare" : "Decide"}, read-only: the case is in {now === "prepare" ? "Prepare" : "Decide"}.{" "}
          <a href={`#/case/${caseRef}`}>Go to {now === "prepare" ? "Prepare" : "Decide"}</a>
        </p>
      )}
    </>
  );
}

/** "Hand over to Decide" (§3): the one required line, the reason beside the disabled button, what is left open. */
export function HandOver({ caseRef }: { caseRef: string }) {
  const pc = usePart();
  const [wrong, setWrong] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  if (!pc?.st || pc.st.part !== "prepare" || pc.st.copy !== "open") return null;
  const st = pc.st;
  const judged = st.judged?.length ?? 0;
  const left = st.toJudge ?? 0;
  const go = async () => {
    setBusy(true); setErr(null);
    const r = await pc.move({ action: "handover", wrong });
    setBusy(false);
    if (!r.ok) { setErr(r.message); return; }
    pc.say("Handed over. The case is in Decide.");
    if (location.hash !== `#/case/${caseRef}`) history.replaceState(null, "", `#/case/${caseRef}`);
    window.dispatchEvent(new HashChangeEvent("hashchange"));
    setTimeout(() => document.getElementById("part-link-decide")?.focus(), 0);
  };
  const ready = !!wrong.trim() && !busy;
  return (
    <section className="card stack-sm hand-over" aria-labelledby="handover-h">
      <h2 id="handover-h" style={{ fontSize: 20 }}>Hand over to Decide</h2>
      <p className="small muted">{judged === 1 ? "1 link judged" : `${judged} links judged`} · {left === 1 ? "1 left to judge" : `${left} left to judge`}</p>
      {left > 0 ? (
        <p className="small">
          Judge {left === 1 ? "the possible link" : "the possible links"} first, or hand the case over with {left === 1 ? "it" : "them"} open.
          Left open, {left === 1 ? "it is" : "they are"} listed for the officer under “Not yet judged”, and never drawn, briefed or put in a letter.
        </p>
      ) : (
        <p className="small">Decide asks the firm and records how the case ends. Say what would show this case is wrong, so the officer can look for it.</p>
      )}
      <form className="stack-sm" onSubmit={(e) => { e.preventDefault(); if (ready) void go(); }}>
        <label className="small stack-sm" style={{ gap: 4 }} htmlFor="handover-wrong">
          <strong>What would show this is wrong? (required)</strong>
        </label>
        <input id="handover-wrong" type="text" value={wrong} maxLength={240} onChange={(e) => setWrong(e.target.value)} disabled={busy}
          placeholder="e.g. different dates of birth on the entries" />
        <div className="row">
          <button type="submit" className="btn primary" disabled={!ready} aria-describedby={wrong.trim() ? undefined : "handover-why"}>{busy ? "Handing over…" : "Hand over"}</button>
          {!wrong.trim() && <span id="handover-why" className="small muted">Write what would show this is wrong.</span>}
        </div>
        {err && <p className="small" role="alert">The case was not handed over: {err}</p>}
      </form>
    </section>
  );
}

/** Prepare's view on a case that is not in Prepare: who handed it over and what they said would show it wrong. */
export function PreparedLine() {
  const pc = usePart();
  const p = pc?.st?.prepared;
  if (!pc?.st || pc.st.part === "prepare") return null;
  return (
    <section className="card stack-sm" aria-labelledby="prepared-h">
      <h2 id="prepared-h" className="h-small">Prepare</h2>
      {p ? (<>
        <p className="small">Prepared by {who(p.by)}, {whenShort(p.at)}.</p>
        <p className="small">What would show this is wrong: “{p.wrong}”</p>
        {p.leftOpen.length > 0 && <p className="small">Left open: {p.leftOpen.join("; ")}.</p>}
      </>) : (
        <p className="small">Record matching found no pair on this case that changes what the checks find, so it opened in Decide.</p>
      )}
    </section>
  );
}

/** The records "Is there a risk to address?" counts: every record the case's fired checks cite. */
export function hitRecords(hits: Hit[]): string[] {
  return [...new Set(hits.flatMap((h) => h.refs.map((r) => r.rec).filter((x): x is string => !!x)))];
}

/** "Is there a risk to address?" (§11.4): the officer's first act in Decide. Holds Next step's place until answered. */
export function FirstLook({ hits, firm, checkNames }: { hits: Hit[]; firm: string; checkNames: string }) {
  const pc = usePart();
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [noRisk, setNoRisk] = useState(false);
  const yesRef = useRef<HTMLButtonElement>(null);
  if (!pc?.st || pc.st.part !== "decide" || pc.st.copy !== "open") return null;
  const look = pc.st.firstLook;
  if (look) return <p className="small first-look-done card"><strong>Risk to address: yes</strong> · {whCap(look.by)}, {whenShort(look.at)}</p>;
  const recs = hitRecords(hits);
  const opened = recs.length ? recs.filter((r) => pc.seen.includes(r)).length : pc.seen.length;
  const can = opened > 0 && !busy;
  const yes = async () => {
    setBusy(true); setErr(null);
    const r = await pc.move({ action: "firstlook", seen: pc.seen });
    setBusy(false);
    if (!r.ok) { setErr(r.message); return; }
    pc.say("Risk to address: yes. Next step is below.");
  };
  return (
    <section className="card stack-sm first-look" aria-labelledby="look-h">
      <h2 id="look-h" style={{ fontSize: 20 }}>Is there a risk to address?</h2>
      <p className="small">
        {hits.length ? <>{checkNames} found a pattern on this case. Look at the records before anything else.</>
          : copyFires(pc.st).length ? <>{andWords(copyFires(pc.st))} fires on this case's copy with the link judged in Prepare. Look at the records it rests on before anything else.</>
          : <>No check fired on this case. Look at its records before anything else.</>}
      </p>
      {recs.length > 0 && (
        <p className="small muted">
          Opened {opened} of {recs.length} {recs.length === 1 ? "record" : "records"} in “Checks that fired”.{" "}
          {opened === 0 && hits[0] && <a href={`#card-${hits[0].id}`} onClick={(e) => toRecords(e, hits[0].id)}>Go to the records</a>}
        </p>
      )}
      {!noRisk && (
        <div className="row first-look-buttons">
          <button ref={yesRef} type="button" className="btn primary" disabled={!can} aria-describedby={opened ? undefined : "look-why"} onClick={yes}>Yes: work this case</button>
          <button type="button" className="btn" disabled={!can} aria-describedby={opened ? undefined : "look-why"} onClick={() => setNoRisk(true)}>No risk to address</button>
          {!opened && <span id="look-why" className="small muted">Open at least one record first.</span>}
        </div>
      )}
      {err && <p className="small" role="alert">{err}</p>}
      {noRisk && (
        <CloseCase firm={firm} needsBrief={false} briefed={false} letter={null} letterHere={false} toBrief={() => undefined}
          preset="no-risk" seen={pc.seen} onCancel={() => { setNoRisk(false); setTimeout(() => yesRef.current?.focus(), 0); }} />
      )}
      <details className="fold">
        <summary className="small">Why ask this first</summary>
        <p className="small">
          A check finds a pattern, not a risk. HMRC’s manual tells its caseworkers to “never start a compliance check unless
          there is a risk to address”. Answering here takes one look and one line.
        </p>
      </details>
    </section>
  );
}

const whCap = whoCap;

/** Take the officer to the first check's cited records and focus the first one. */
function toRecords(e: React.MouseEvent, id: string) {
  e.preventDefault();
  const card = document.getElementById(`card-${id}`);
  const first = card?.querySelector<HTMLElement>(".rec-open");
  (first ?? card)?.scrollIntoView({ behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "center" });
  first?.focus({ preventScroll: true });
}

/** Prepare's place for the brief: the brief is made in Decide, after the links are judged. */
export function PrepareBriefNote() {
  return (
    <p className="note-line prepare-brief-note">
      Brief me is in Decide. The brief reads the case after the hand-over, so it includes the links you accept.
    </p>
  );
}

/** Decide's view on a case still in Prepare. */
/** §6 "Office changed after hand-over": Get changes or Pull them in found a record an accepted link rests on changed
 * in the office. The case cannot close until the link is sent back and judged again in Prepare. */
export function NewLookWaits() {
  const pc = usePart();
  const n = Object.keys(pc?.st?.newLook ?? {}).length;
  if (!pc?.st || pc.st.part !== "decide" || pc.st.copy !== "open" || !n) return null;
  return (
    <section className="card stack-sm new-look-waits" aria-labelledby="new-look-h">
      <h2 id="new-look-h" className="h-small">{n === 1 ? "1 judgment needs a new look" : `${n} judgments need a new look`}</h2>
      <p className="small">
        A record {n === 1 ? "it rests" : "they rest"} on changed in the office since the hand-over. Closing waits until{" "}
        {n === 1 ? "it is" : "they are"} sent back and judged again in Prepare.
      </p>
      <p className="small"><a href="#judged-h" onClick={(e) => { e.preventDefault(); const h = document.getElementById("judged-h"); h?.scrollIntoView({ block: "start" }); h?.setAttribute("tabindex", "-1"); h?.focus(); }}>Go to the judgments</a></p>
    </section>
  );
}

export function DecideWaits() {
  const pc = usePart();
  if (!pc?.st || pc.st.part !== "prepare") return null;
  return (
    <section className="card stack-sm" aria-labelledby="decide-wait-h">
      <h2 id="decide-wait-h" className="h-small">Decide has not started</h2>
      <p className="small">
        {pc.st.sentBack ? "The case was sent back to Prepare. " : ""}Decide starts when Prepare hands the case over: then the
        officer answers “Is there a risk to address?”, writes the letter and closes the case.
      </p>
    </section>
  );
}
