import { useEffect, useState } from "react";
import { caseGuesses, closeCase, closedCases, type CaseGuess, type Recheck } from "../data";
import { CLOSE_REASON_MAX, OUTCOMES, OUTCOME_KEYS, type Closed, type OutcomeKey } from "../closing";
import { useCaseClosed } from "../caseClosed";
import type { LetterState } from "../letterStage";
import { CheckAgain } from "./CheckAgain";

const day = (iso: string) => new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });

/** Open the copy card's details and its fingerprints, and take the officer there (the static site, which cannot run
 * verify_case yet). */
function toSeal(e: React.MouseEvent) {
  e.preventDefault();
  const card = document.getElementById("copy-details") as HTMLDetailsElement | null;
  if (!card) return;
  card.open = true;
  const fp = document.getElementById("copy-fingerprints") as HTMLDetailsElement | null;
  if (fp) fp.open = true;
  card.scrollIntoView({ behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start" });
  (card.querySelector("summary") as HTMLElement | null)?.focus({ preventScroll: true });
}

/** The line at the top of the rail once a case is closed: how it ended, who closed it, and its seal. */
export function ClosedLine() {
  const st = useCaseClosed();
  const c = st?.closed;
  const [again, setAgain] = useState<Recheck | null>(null);
  const shut = !!(st && c && st.sealed);
  useEffect(() => {
    if (!shut || !st) return;
    let live = true;
    closedCases().then((all) => { if (live) setAgain(all[st.firm]?.recheck ?? null); }, () => undefined);
    return () => { live = false; };
  }, [shut, st?.firm]);  // eslint-disable-line react-hooks/exhaustive-deps
  if (!st || !c || !st.sealed) return null;
  const fp = st.copy?.seal?.sealSha256 ?? st.copy?.seal?.exportSha256 ?? "";
  return (
    <section className="card closed-line" aria-labelledby="closed-h" role="status">
      <h2 id="closed-h" className="h-small">Case closed</h2>
      <p className="small">
        Closed {day(c.at)} by {c.officer}: <strong>{c.outcomeLabel}</strong>. {c.reason.replace(/\.?$/, ".")}
      </p>
      {st.copy?.seal?.letter?.line && <p className="small">{st.copy.seal.letter.line.replace(/^Letter: /, "The letter: ").replace(/\d{4}-\d{2}-\d{2}/g, (d) => day(d))}.</p>}
      {again && (
        <p className="small recheck-line">
          <span className={`badge ${again.holds ? "green" : "amber"}`}>{again.holds ? "Still holds" : "No longer holds"}</span>{" "}
          {again.holds
            ? `Re-checked ${day(again.at)} after ${again.line.replace(/^Still holds after /, "").replace(/\.$/, "")}: the same result.`
            : `Re-checked ${day(again.at)}: ${again.line.replace(/^No longer holds: /, "")} The case is back with you; the sealed file stays as it was.`}
        </p>
      )}
      {c.leftOpen.length > 0 && (
        <p className="note-line">{c.leftOpen.length === 1 ? "One suggestion was" : `${c.leftOpen.length} suggestions were`} left open with a note.</p>
      )}
      <p className="small">
        Sealed, fingerprint <span className="mono">{fp.slice(0, 12)}</span>.
        {st.copy?.inBrowser && <>{" "}<a href={`#/case/${st.firm}`} onClick={toSeal}>See its fingerprints</a></>}
      </p>
      {!st.copy?.inBrowser && <CheckAgain firm={st.firm} />}
      {st.copy?.inBrowser && <p className="note-line">Kept in this browser&rsquo;s local storage, not on a server.</p>}
    </section>
  );
}

/** "Close the case" in Next step (4zv): an outcome, a one-line reason, and a note on any suggestion still open. One
 * action records it and seals the case file. "Information request sent" needs the letter marked sent (`letter`: the
 * case's letter, null when the case has none to send). */
export function CloseCase({ firm, needsBrief, briefed, letter, letterHere, toBrief }: {
  firm: string; needsBrief: boolean; briefed: boolean; letter: LetterState | null; letterHere: boolean; toBrief: (e: React.MouseEvent) => void;
}) {
  const st = useCaseClosed();
  const [open, setOpen] = useState(false);
  const [outcome, setOutcome] = useState<OutcomeKey | null>(null);
  const [reason, setReason] = useState("");
  const [waiting, setWaiting] = useState<CaseGuess[] | null>(null);
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => { setOpen(false); setOutcome(null); setReason(""); setNotes({}); setAsking(false); setErr(null); }, [firm]);
  useEffect(() => {
    if (!open) return;
    let live = true;
    setWaiting(null);
    caseGuesses(firm).then((r) => { if (live) setWaiting(r.ok ? r.data.guesses.filter((g) => g.status === "proposed") : []); });
    return () => { live = false; };
  }, [open, firm]);

  if (!st || st.sealed || !st.copy) return null;
  const blockers: React.ReactNode[] = [];
  if (needsBrief && !briefed) blockers.push(<a key="b" href={`#/case/${firm}`} onClick={toBrief}>Read the case brief first</a>);
  const unnoted = (waiting ?? []).filter((g) => !(notes[g.guessId] ?? "").trim());
  if (unnoted.length) blockers.push(<span key="g">Decide {unnoted.length === 1 ? "the open suggestion" : `the ${unnoted.length} open suggestions`} in the suggestions card, or leave a note on {unnoted.length === 1 ? "it" : "each"} below</span>);
  if (!outcome) blockers.push(<span key="o">Pick how the case ended</span>);
  const sent = letter?.state === "sent";
  if (outcome === "request-sent" && !sent) blockers.push(<span key="l">{!letter ? "This case has no information request to send; pick another outcome" : letterHere ? "Mark the information request as sent first, above" : "The information request goes out through the group case; mark it sent there first"}</span>);
  if (!reason.trim()) blockers.push(<span key="r">Write a one-line reason</span>);
  const ready = waiting !== null && blockers.length === 0;

  const close = async () => {
    if (!outcome) return;
    setBusy(true); setErr(null);
    const r = await closeCase(firm, { outcome, reason, notes }, !!letter);
    setBusy(false); setAsking(false);
    if (!r.ok) setErr(r.message);
  };

  if (!open)
    return (
      <div className="row close-case">
        <button type="button" className="btn" aria-expanded={false} aria-controls="close-form" onClick={() => setOpen(true)}>Close the case</button>
      </div>
    );
  return (
    <form id="close-form" className="stack-sm close-form" aria-labelledby="close-h" onSubmit={(e) => { e.preventDefault(); if (ready) setAsking(true); }}>
      <h3 id="close-h" className="h-small">Close the case</h3>
      <fieldset className="close-outcomes">
        <legend className="small"><strong>How did the case end?</strong></legend>
        {OUTCOME_KEYS.map((k) => (
          <label key={k} className="small close-outcome">
            <input type="radio" name="outcome" value={k} checked={outcome === k} onChange={() => setOutcome(k)} disabled={asking} />
            <span>{OUTCOMES[k]}{k === "request-sent" && !sent && <span className="muted">{letter ? " (once the letter is marked sent)" : " (no letter on this case)"}</span>}</span>
          </label>
        ))}
      </fieldset>
      <label className="small stack-sm" style={{ gap: 4 }}>
        <strong>Reason, in one line</strong>
        <input type="text" value={reason} maxLength={CLOSE_REASON_MAX} onChange={(e) => setReason(e.target.value)} disabled={asking}
          placeholder="e.g. The firm sent the agreement behind the payments" />
      </label>
      {letter && <p className="note-line">{sent ? "The information request is marked sent; the case file records it." : "The information request is not marked sent yet."}</p>}
      {waiting === null && <p className="small muted" role="status">Looking for open suggestions…</p>}
      {waiting && waiting.length > 0 && (
        <fieldset className="close-notes stack-sm">
          <legend className="small"><strong>Suggestions still open</strong></legend>
          {waiting.map((g) => (
            <label key={g.guessId} className="small stack-sm" style={{ gap: 4 }}>
              <span><span className="mono">{g.a}</span> and <span className="mono">{g.b}</span>: {g.says.replace(/\.+$/, "")}. Why leave it open?</span>
              <input type="text" value={notes[g.guessId] ?? ""} maxLength={CLOSE_REASON_MAX} disabled={asking}
                onChange={(e) => setNotes((n) => ({ ...n, [g.guessId]: e.target.value }))} />
            </label>
          ))}
        </fieldset>
      )}
      {blockers.length > 0 && waiting !== null && (
        <div className="small close-blockers" id="close-blockers">
          <span>Before closing:</span>
          <ul className="plain">{blockers.map((b, i) => <li key={i}>{b}</li>)}</ul>
        </div>
      )}
      {err && <p className="small" role="alert">The case was not closed: {err}</p>}
      {asking ? (
        <div className="stack-sm" role="alertdialog" aria-labelledby="close-confirm">
          <p className="small" id="close-confirm"><strong>Closing seals the case file for good.</strong> Nothing can be added to it or decided on it afterwards.</p>
          <div className="row">
            <button type="button" className="btn primary" onClick={close} disabled={busy} autoFocus>{busy ? "Closing…" : "Close and seal"}</button>
            <button type="button" className="btn ghost" onClick={() => setAsking(false)} disabled={busy}>Cancel</button>
          </div>
        </div>
      ) : (
        <div className="row">
          <button type="submit" className="btn" disabled={!ready} aria-describedby={blockers.length ? "close-blockers" : undefined}>Close the case</button>
          <button type="button" className="btn ghost" onClick={() => setOpen(false)}>Not now</button>
        </div>
      )}
    </form>
  );
}

export type { Closed };
