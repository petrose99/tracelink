import { useEffect, useRef, useState } from "react";
import { letterStep } from "../data";
import { isStaticSite } from "../relate/client";
import { dayWords, lookWaiting, withDue, type LetterBody, type LetterState } from "../letterStage";

const NAME_MAX = 60;
const LINE_MAX = 200;
const MADE_UP = "MADE-UP CASE: NOT FOR SENDING\n\n";

/** True when the page was opened from a second-look link (#/case/<ref>?look=1). */
export function useLookLink(): boolean {
  const read = () => new URLSearchParams(window.location.hash.split("?")[1] ?? "").get("look") === "1";
  const [on, setOn] = useState(read);
  useEffect(() => {
    const f = () => setOn(read());
    window.addEventListener("hashchange", f);
    return () => window.removeEventListener("hashchange", f);
  }, []);
  return on;
}

type Step = (body: LetterBody) => Promise<boolean>;

function useStep(firm: string, setLetter: (l: LetterState) => void) {
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const step: Step = async (body) => {
    setBusy(true); setErr(null);
    const r = await letterStep(firm, body);
    setBusy(false);
    if (!r.ok) { setErr(r.message); return false; }
    setLetter(r.data);
    return true;
  };
  return { busy, err, step };
}

function HowNames() {
  return (
    <details className="note-line">
      <summary>How names work here</summary>
      <p>Tracelink has no sign-in, so names are typed. The case file keeps each name as it was typed.</p>
    </details>
  );
}

/** "No second look: {reason}" (or "No new look" after a change), in a fold. */
function NoLook({ stale, busy, step }: { stale: boolean; busy: boolean; step: Step }) {
  const [reason, setReason] = useState("");
  return (
    <details className="second-look-fold">
      <summary className="small">{stale ? "No new look is possible" : "No one else can look"}</summary>
      <form className="stack-sm" onSubmit={(e) => { e.preventDefault(); if (reason.trim()) step({ action: "nolook", reason }); }}>
        <label className="field">{stale ? "No new look:" : "No second look:"}
          <input type="text" value={reason} maxLength={LINE_MAX} placeholder="e.g. I am the only officer at this station this month"
            onChange={(e) => setReason(e.target.value)} />
        </label>
        <div className="row"><button type="submit" className="btn ghost" aria-disabled={!reason.trim() || busy}>Record why</button></div>
        <p className="note-line">This counts in place of the look. The ledger and the seal show the reason.</p>
      </form>
    </details>
  );
}

function AskForm({ label, start, busy, step }: { label: string; start?: string; busy: boolean; step: Step }) {
  const [who, setWho] = useState(start ?? "");
  return (
    <form className="row second-look-ask" onSubmit={(e) => { e.preventDefault(); if (who.trim()) step({ action: "ask", reviewer: who }); }}>
      <label className="field">Who will look?
        <input type="text" value={who} maxLength={NAME_MAX} autoComplete="name" onChange={(e) => setWho(e.target.value)} />
      </label>
      <button type="submit" className="btn primary" aria-disabled={!who.trim() || busy}>{label}</button>
    </form>
  );
}

function CopyLink({ href, of }: { href: string; of?: string }) {
  const [done, setDone] = useState(false);
  const full = `${window.location.origin}${window.location.pathname}${href}`;
  return (
    <div className="stack-sm">
      <div className="row">
        <input type="text" readOnly value={full} aria-label="Link to the second look" className="mono second-look-link" onFocus={(e) => e.target.select()} />
        <button type="button" className="btn ghost" onClick={() => { navigator.clipboard?.writeText(full).then(() => setDone(true), () => setDone(false)); }}>Copy the link</button>
      </div>
      <p className="note-line" role="status">{done ? "Link copied. " : ""}Send it to {of ?? "your colleague"}: it opens this case {isStaticSite ? "in this browser (this demo keeps its work in local storage)" : "on this server"}, with the letter to look at.</p>
    </div>
  );
}

/** The officer's view of the second look under a signed letter (letter-stage-ux.md §4 and §6). */
export function SecondLookOfficer({ pageRef, firm, letter, setLetter }: { pageRef: string; firm: string; letter: LetterState; setLetter: (l: LetterState) => void }) {
  const { busy, err, step } = useStep(firm, setLetter);
  const lk = letter.look ?? "none";
  const href = `#/case/${pageRef}?look=1`;
  const why = letter.lookRule
    ? `A second look is asked for: this letter rests on a ${letter.lookRuleKind ?? "link"} you accepted yourself (${letter.lookRule.replace(/, (\d{4}-\d{2}-\d{2})$/, (_, d: string) => `, ${dayWords(d)}`)}).`
    : null;
  return (
    <div className="stack-sm second-look" aria-labelledby="look-h">
      <h3 id="look-h" className="h-small">Second look</h3>
      {lk === "none" && why && (
        <>
          <p className="small">{why}</p>
          <AskForm label="Ask for a second look" busy={busy} step={step} />
          <NoLook stale={false} busy={busy} step={step} />
        </>
      )}
      {lk === "none" && !why && (
        <details className="second-look-fold">
          <summary className="small">Ask for a second look anyway</summary>
          <p className="note-line">No rule asks for one on this letter: it does not rest on a link you accepted yourself.</p>
          <AskForm label="Ask for a second look" busy={busy} step={step} />
        </details>
      )}
      {lk === "asked" && (
        <>
          <p className="small" role="status">Waiting for {letter.lookOf}&rsquo;s look since {dayWords(letter.lookAskedAt)}.</p>
          <CopyLink href={href} of={letter.lookOf} />
          <NoLook stale={false} busy={busy} step={step} />
        </>
      )}
      {lk === "agreed" && <p className="small look-ok" role="status">Second look: {letter.lookBy}, {dayWords(letter.lookAt)}: agreed.</p>}
      {lk === "change" && <p className="small look-stop" role="status">{letter.lookBy} asked for a change, {dayWords(letter.lookAt)}: &ldquo;{letter.lookLine}&rdquo;. Change the letter, then ask for a new look.</p>}
      {lk === "stopped" && <p className="small look-stop" role="status">{letter.lookBy} stopped the letter, {dayWords(letter.lookAt)}: &ldquo;{letter.lookLine}&rdquo;. Change the letter, or close the case with another outcome.</p>}
      {lk === "stale" && (
        <>
          <p className="small" role="status">The letter changed after {letter.lookBy}&rsquo;s look on {dayWords(letter.lookAt)}. It needs a new look.</p>
          <AskForm label={`Ask ${letter.lookBy} again`} start={letter.lookBy} busy={busy} step={step} />
          <NoLook stale busy={busy} step={step} />
        </>
      )}
      {lk === "waived" && <p className="small" role="status">No second look: &ldquo;{letter.noLook}&rdquo; ({letter.noLookBy}, {dayWords(letter.noLookAt)}).</p>}
      {(lk === "none" || lk === "asked" || lk === "stale") && <HowNames />}
      {err && <p className="small" role="alert">Not done: {err}</p>}
    </div>
  );
}

/** Why Mark as sent waits, for the button's description; null when it may go. */
export const sendWaits = (l: LetterState) => lookWaiting(l);

/** The colleague's view, opened from the second-look link: the letter read-only, what to look at, and three results. */
export function SecondLookReview({ firmName, letter, firm, setLetter }: { firmName: string; firm: string; letter: LetterState; setLetter: (l: LetterState) => void }) {
  const { busy, err, step } = useStep(firm, setLetter);
  const [name, setName] = useState("");
  const [line, setLine] = useState("");
  const [need, setNeed] = useState<"change" | "stop" | null>(null);
  const box = useRef<HTMLElement>(null);
  useEffect(() => { box.current?.scrollIntoView({ block: "nearest" }); box.current?.focus({ preventScroll: true }); }, []);
  const send = (result: "agree" | "change" | "stop") => {
    if (!name.trim() || busy) return;
    if (result !== "agree" && !line.trim()) { setNeed(result); return; }
    step({ action: "look", reviewer: name, result, line: result === "agree" ? undefined : line });
  };
  const because = letter.lookRule
    ? `because the letter rests on a ${letter.lookRuleKind ?? "link"} they accepted themselves (${letter.lookRule.replace(/, \d{4}-\d{2}-\d{2}$/, "")})`
    : "without a rule asking for it";
  return (
    <section ref={box} tabIndex={-1} className="stack-sm second-look-review" aria-labelledby="review-h">
      <h3 id="review-h" className="h-small">Second look: letter to {firmName}</h3>
      <p className="small">Asked by {String(letter.lookAskedBy ?? "").replace(/^./, (x) => x.toUpperCase())}, {dayWords(letter.lookAskedAt)}, of {letter.lookOf}, {because}. The four checks before sign-off all passed.</p>
      <div className="small">
        <strong>Look at:</strong>
        <ul>
          <li>Do the records support the risk? The case brief and the drawing on this page show them.</li>
          <li>Does each question follow from a record?</li>
          <li>Does the letter ask only for what this risk needs?</li>
          <li>Would the firm read it as a question, not a finding?</li>
        </ul>
      </div>
      <div className="letter" tabIndex={0} aria-label="The letter as signed off, made-up case: not for sending">{MADE_UP + withDue(letter.text ?? "", null)}</div>
      <label className="field">Your name
        <input type="text" value={name} maxLength={NAME_MAX} autoComplete="name" onChange={(e) => setName(e.target.value)} />
      </label>
      <label className="field">One line, needed to ask for a change or to stop the letter
        <input type="text" value={line} maxLength={LINE_MAX} aria-invalid={need !== null && !line.trim()} onChange={(e) => { setLine(e.target.value); setNeed(null); }} />
      </label>
      {need && !line.trim() && <p className="small" role="alert">Write one line on {need === "change" ? "what should change" : "why the letter should stop"}.</p>}
      <div className="row">
        <button type="button" className="btn primary" aria-disabled={!name.trim() || busy} onClick={() => send("agree")}>Agree</button>
        <button type="button" className="btn ghost" aria-disabled={!name.trim() || busy} onClick={() => send("change")}>Ask for a change</button>
        <button type="button" className="btn ghost" aria-disabled={!name.trim() || busy} onClick={() => send("stop")}>Stop the letter</button>
      </div>
      {!name.trim() && <p className="note-line">Type your name first. It must not be the name of the officer who signed off.</p>}
      <HowNames />
      {err && <p className="small" role="alert">Not done: {err}</p>}
    </section>
  );
}
