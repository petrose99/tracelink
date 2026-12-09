import { useEffect, useState } from "react";
import { caseGuesses, caseReviews, closeCase, closedCases, reopenCase, type CaseGuess, type EarlierReview, type Recheck, type RecheckChange, type SealDecision } from "../data";
import { isStaticSite } from "../relate/client";
import { RoleNote } from "../roleSwitch";
import { useRole } from "../staff";
import { CLOSE_REASON_MAX, OUTCOMES, OUTCOME_KEYS, type Closed, type OutcomeKey } from "../closing";
import { useCaseClosed } from "../caseClosed";
import type { LetterState } from "../letterStage";
import { CheckAgain } from "./CheckAgain";

const cap = (t: string) => t.charAt(0).toUpperCase() + t.slice(1);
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
/** The latest re-check of the page's closed case (rc1), or null: read from GET /api/closed once the case is sealed. */
export function useRecheck(): Recheck | null {
  const st = useCaseClosed();
  const [again, setAgain] = useState<Recheck | null>(null);
  const shut = !!(st && st.closed && st.sealed);
  useEffect(() => {
    setAgain(null);
    if (!shut || !st) return;
    let live = true;
    closedCases().then((all) => { if (live) setAgain(all[st.firm]?.recheck ?? null); }, () => undefined);
    return () => { live = false; };
  }, [shut, st?.firm]);  // eslint-disable-line react-hooks/exhaustive-deps
  return again;
}

export function ClosedLine() {
  const st = useCaseClosed();
  const c = st?.closed;
  const again = useRecheck();
  if (!st || !c || !st.sealed) return null;
  const fp = st.copy?.seal?.sealSha256 ?? st.copy?.seal?.exportSha256 ?? "";
  return (
    <section className="card closed-line" aria-labelledby="closed-h" role="status">
      <h2 id="closed-h" className="h-small">Case closed</h2>
      <p className="small">
        Closed {day(c.at)} by {c.officer}: <strong>{c.outcomeLabel}</strong>. {c.reason.replace(/\.?$/, ".")}
      </p>
      {st.copy?.madeBy === "demo setup" && <p className="note-line">{st.copy.shipped ? "Made when this site was built." : "Made by the demo setup when this server first started."}</p>}
      {st.copy?.seal?.letter?.line && <p className="small">{st.copy.seal.letter.line.replace(/^Letter: /, "The letter: ").replace(/\d{4}-\d{2}-\d{2}/g, (d) => day(d))}.</p>}
      {again && (<>
        <p className="small recheck-line">
          <span className={`badge ${again.holds ? "green" : "amber"}`}>{again.holds ? "Still holds" : "No longer holds"}</span>{" "}
          {again.holds
            ? `Re-checked ${day(again.at)} after ${again.line.replace(/^Still holds after /, "").replace(/\.$/, "")}: the same result.`
            : `Re-checked ${day(again.at)}: ${again.line.replace(/^No longer holds: /, "")} The case is back with you; the sealed file stays as it was.`}
        </p>
        {(again.changes?.length ?? 0) > 0 && <AmendmentFold changes={again.changes!} />}
        {!again.holds && <ReopenAsk firm={st.firm} />}
      </>)}
      {c.leftOpen.length > 0 && (
        <p className="note-line">{c.leftOpen.length === 1 ? "One suggestion was" : `${c.leftOpen.length} suggestions were`} left open with a note.</p>
      )}
      <p className="small">
        Sealed, fingerprint <span className="mono">{fp.slice(0, 12)}</span>.
        {st.copy?.inBrowser && <>{" "}<a href={`#/case/${st.firm}`} onClick={toSeal}>See its fingerprints</a></>}
      </p>
      {!st.copy?.inBrowser && <CheckAgain firm={st.firm} />}
      <DecisionsFold decisions={st.copy?.seal?.decisions ?? []} closed={c} after={again?.history ?? (again ? [again] : [])} />
      {st.copy?.inBrowser && <p className="note-line">Kept in this browser&rsquo;s local storage, not on a server.</p>}
    </section>
  );
}

/** ro2: on a sealed case that no longer holds, the officer opens a second review: a new copy of the case from the
 * office's records as they are now. One confirm line says the sealed file stays as it was. Server only. */
function ReopenAsk({ firm }: { firm: string }) {
  const role = useRole();
  const [ask, setAsk] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  if (isStaticSite)
    return <p className="note-line">Opening a second review needs the server: run <span className="mono">python server.py</span> (see the README).</p>;
  const officer = role === "officer";
  const go = async () => {
    setBusy(true);
    setErr(null);
    const r = await reopenCase(firm);
    if (r.ok) { window.location.reload(); return; }
    setBusy(false);
    setErr(r.message);
  };
  return (
    <div className="stack-sm reopen-ask">
      {!ask
        ? <div className="row"><button type="button" className="btn primary" disabled={!officer} aria-describedby={officer ? undefined : "reopen-role"}
            onClick={() => setAsk(true)}>Open a second review</button></div>
        : <>
          <p className="small">A new copy of the case is made from the office&rsquo;s records as they are now, the amendment included. The sealed file stays as it was.</p>
          <div className="row">
            <button type="button" className="btn primary" onClick={go} disabled={busy}>{busy ? "Opening…" : "Open the second review"}</button>
            <button type="button" className="btn" onClick={() => setAsk(false)} disabled={busy}>Cancel</button>
          </div>
        </>}
      {!officer && <RoleNote id="reopen-role" needed="officer" doing="open a second review" />}
      {err && <p className="small" role="alert">{err}</p>}
    </div>
  );
}

/** ro2: at the top of a second review, the review it follows: closed when, by whom, how, its seal and why it came
 * back, with the first review to read (sealed, never written again) and "Check this case again" on its seal. */
export function SecondReviewLine() {
  const st = useCaseClosed();
  const r = st?.copy?.reopened;
  const [earlier, setEarlier] = useState<EarlierReview[] | null>(null);
  const n = st?.copy?.review ?? 1;
  useEffect(() => {
    setEarlier(null);
    if (!st || n < 2) return;
    let live = true;
    caseReviews(st.firm).then((e) => { if (live) setEarlier(e); }, () => undefined);
    return () => { live = false; };
  }, [st?.firm, n]);  // eslint-disable-line react-hooks/exhaustive-deps
  if (!st || !r || n < 2) return null;
  const first = earlier?.find((e) => e.review === r.after.review);
  const out = r.after.outcome;
  const fp = (r.after.sealSha256 ?? "").slice(0, 12);
  const after = (r.why ?? "").replace(/^No longer holds: /, "").replace(/, so .*$/, "").replace(/\.$/, "");
  const title = n === 2 ? "Second review" : `Review ${n}`;
  return (
    <section className="card second-review" aria-labelledby="second-review-h">
      <h2 id="second-review-h" className="h-small">{title}</h2>
      <p className="small">
        The {r.after.review === 1 ? "first" : `review ${r.after.review}`} review was closed {out ? `${day(out.at)} by ${out.officer}: ` : ""}<strong>{out?.outcomeLabel ?? "sealed"}</strong>.
        {" "}Sealed, fingerprint <span className="mono">{fp}</span>; it no longer holds after {after || "an amendment"}.
      </p>
      {st.copy?.check && !st.copy.check.same && (
        <p className="small">On this new copy the nine checks find {st.copy.check.findings === 0 ? "nothing for this firm" : `${st.copy.check.findings} finding${st.copy.check.findings === 1 ? "" : "s"} for this firm`}. The main finding on this page is the officeThe finding below is the office&rsquo;s, which does not read amendments yet: weigh it against the amended records.rsquo;s, and the office does not read amendments yet: weigh it against the amended records.</p>
      )}
      <p className="note-line">Opened {day(r.at)} by {r.officer}. This copy was made from the office&rsquo;s records as they are now; the sealed file stays as it was.</p>
      <details className="fold" id="first-review">
        <summary>Read the {r.after.review === 1 ? "first" : `earlier`} review</summary>
        {!first ? <p className="small muted">{earlier ? "The earlier review could not be read." : "Reading the sealed review…"}</p> : (
          <div className="stack-sm">
            <p className="small">Read only: <span className="mono">{first.file}</span>, sealed {day(first.seal?.sealedAt ?? r.after.sealedAt ?? r.at)}.</p>
            {first.closed && <p className="small">Closed by {first.closed.officer}: <strong>{first.closed.outcomeLabel}</strong>. {first.closed.reason.replace(/\.?$/, ".")}</p>}
            {first.seal?.letter?.line && <p className="small">{first.seal.letter.line.replace(/^Letter: /, "The letter: ").replace(/\d{4}-\d{2}-\d{2}/g, (d) => day(d))}.</p>}
            {(first.seal?.result?.length ?? 0) > 0 && <p className="small">What the checks found then: {first.seal!.result!.map((h) => h.title).join("; ")}.</p>}
            {first.rechecks.map((x) => (
              <p key={x.at + x.line} className="small"><span className={`badge ${x.holds ? "green" : "amber"}`}>{x.holds ? "Still holds" : "No longer holds"}</span> Re-checked {day(x.at)}.</p>
            ))}
            <CheckAgain firm={st.firm} review={first.review} />
          </div>
        )}
      </details>
    </section>
  );
}

/** Where an amendment came from, in plain words: by the kind of record it replaces, else by its source. */
const AMENDED_FROM: Record<string, string> = {
  CitReturn: "Company tax returns", VatReturn: "VAT returns", Invoice: "Invoices", DIRECTS: "Company register",
  BankAccount: "Bank account register",
};
const SOURCE_WORDS: Record<string, string> = {
  "tax-returns": "Tax returns", "e-invoice": "Invoices", "company-register": "Company register", "bank-registry": "Bank account register",
};
const fromWords = (a: RecheckChange) => (a.label && AMENDED_FROM[a.label]) || (a.source && SOURCE_WORDS[a.source]) || a.source || "The office store";

/** "The amendment" (sh1 §4.2): what changed, when it arrived, the record it replaces and where it came from. */
function AmendmentFold({ changes }: { changes: RecheckChange[] }) {
  return (
    <details className="fold closed-fold">
      <summary>{changes.length === 1 ? "The amendment" : `The ${changes.length} amendments`}</summary>
      <ul className="plain stack-sm small">
        {[...changes].sort((x, y) => Number(y.cause) - Number(x.cause)).map((a) => (
          <li key={a.id}>
            {cap(a.what).replace(/\.?$/, ".")}
            {changes.length > 1 && <span className="muted">{a.cause ? " This one changed the result." : " This one changed nothing the checks read."}</span>}
            <dl className="kv">
              <dt>Arrived</dt><dd>{day(a.on)}</dd>
              {a.supersedes && <><dt>Replaces</dt><dd><span className="mono nowrap">{a.supersedes}</span></dd></>}
              <dt>From</dt><dd>{fromWords(a)}</dd>
              <dt>Amendment</dt><dd><span className="mono nowrap">{a.id}</span></dd>
            </dl>
          </li>
        ))}
      </ul>
    </details>
  );
}

/** One kept decision in plain words. */
function decisionWords(d: SealDecision): string {
  const when = (iso?: string) => (iso ? day(iso) : "");
  if (d.decision === "letter") {
    if (d.step === "signoff") return `Letter signed off by ${d.officer ?? "the officer"}`;
    if (d.step === "sent") return `Letter marked sent${d.due ? `; answer by ${when(d.due)}` : ""}`;
    return (d.line ?? "Letter").replace(/\d{4}-\d{2}-\d{2}/g, (x) => when(x));
  }
  if (d.decision === "accept" || d.decision === "reject") {
    const said = d.kind === "same" ? "may be one business" : `may be linked${d.type ? ` (${d.type.toLowerCase().replace(/_/g, " ")})` : ""}`;
    const who = `${d.aName ?? d.a ?? "?"} and ${d.bName ?? d.b ?? "?"}`;
    return `${d.decision === "accept" ? "Accepted" : "Rejected"}: ${who} ${said}.${d.reason ? ` Reason: ${d.reason.replace(/\.?$/, ".")}` : ""}`.replace(/\.$/, "");
  }
  if (d.decision === "part") return partWords(d);
  return d.line ?? d.decision;
}

/** pd1: one move between Prepare and Decide, as the ledger keeps it. */
export function partWords(d: SealDecision): string {
  const by = d.officer ?? "the officer";
  const q = (s?: string | null) => (s ? ` “${s}”` : "");
  switch (d.action) {
    case "opened": return `Opened in ${d.to === "decide" ? "Decide" : "Prepare"}${d.why?.length ? `: ${d.why.join("; ").replace(/\.$/, "")}` : ""}`;
    case "handover": return `Handed over to Decide by ${by}. What would show this is wrong:${q(d.wrong)}`;
    case "sendback": return `Sent back to Prepare by ${by}:${q(d.reason)}`;
    case "agent": return `Returned to Prepare by ${by} to ask the AI agent`;
    case "firstlook": return `Risk to address: yes (${by})`;
    default: return `Moved between parts${d.action ? ` (${d.action})` : ""}`;
  }
}

/** "Decisions on this case" (sh1 §4.2): the seal's decisions oldest first, then the close; re-check lines from the
 * ledger follow under "After the seal". */
function DecisionsFold({ decisions, closed, after }: { decisions: SealDecision[]; closed: Closed; after: { holds: boolean; line: string; at: string }[] }) {
  const kept = [...decisions].sort((x, y) => (x.at ?? "").localeCompare(y.at ?? ""));
  const n = kept.length + 1;
  return (
    <details className="fold closed-fold">
      <summary>Decisions on this case ({n})</summary>
      <ol className="plain-num small decisions-list">
        {kept.map((d, i) => <li key={i}>{decisionWords(d)}.</li>)}
        <li>Closed: {closed.outcomeLabel}.</li>
      </ol>
      {after.length > 0 && (
        <>
          <p className="small after-seal"><strong>After the seal</strong></p>
          <ul className="plain stack-sm small">
            {after.map((r, i) => <li key={i}>Re-checked {day(r.at)}: {r.line}</li>)}
          </ul>
        </>
      )}
    </details>
  );
}

/** "Close the case" in Next step (4zv): an outcome, a one-line reason, and a note on any suggestion still open. One
 * action records it and seals the case file. "Information request sent" needs the letter marked sent (`letter`: the
 * case's letter, null when the case has none to send). */
export function CloseCase({ firm, needsBrief, briefed, letter, letterHere, toBrief, preset, seen, onCancel }: {
  firm: string; needsBrief: boolean; briefed: boolean; letter: LetterState | null; letterHere: boolean; toBrief: (e: React.MouseEvent) => void;
  /** pd1 §11.4: "No risk to address" opens this form in place with its outcome picked and the reason focused. */
  preset?: OutcomeKey; seen?: string[]; onCancel?: () => void;
}) {
  const st = useCaseClosed();
  const [open, setOpen] = useState(!!preset);
  const [outcome, setOutcome] = useState<OutcomeKey | null>(preset ?? null);
  const [reason, setReason] = useState("");
  const [waiting, setWaiting] = useState<CaseGuess[] | null>(null);
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => { setOpen(!!preset); setOutcome(preset ?? null); setReason(""); setNotes({}); setAsking(false); setErr(null); }, [firm, preset]);
  useEffect(() => {
    if (!open) return;
    let live = true;
    setWaiting(null);
    caseGuesses(firm).then((r) => { if (live) setWaiting(r.ok ? r.data.guesses.filter((g) => g.status === "proposed") : []); });
    return () => { live = false; };
  }, [open, firm]);

  if (!st || st.sealed || !st.copy) return null;
  const blockers: React.ReactNode[] = [];
  if (needsBrief && !briefed && outcome !== "no-risk") blockers.push(<a key="b" href={`#/case/${firm}`} onClick={toBrief}>Read the case brief first</a>);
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
    const r = await closeCase(firm, { outcome, reason, notes, seen }, !!letter);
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
      <h3 id="close-h" className="h-small">{preset ? OUTCOMES[preset] : "Close the case"}</h3>
      {preset ? null : <fieldset className="close-outcomes">
        <legend className="small"><strong>How did the case end?</strong></legend>
        {OUTCOME_KEYS.map((k) => (
          <label key={k} className="small close-outcome">
            <input type="radio" name="outcome" value={k} checked={outcome === k} onChange={() => setOutcome(k)} disabled={asking} />
            <span>{OUTCOMES[k]}{k === "request-sent" && !sent && <span className="muted">{letter ? " (once the letter is marked sent)" : " (no letter on this case)"}</span>}</span>
          </label>
        ))}
      </fieldset>}
      <label className="small stack-sm" style={{ gap: 4 }}>
        <strong>{preset === "no-risk" ? "Why is there no risk? (required)" : "Reason, in one line"}</strong>
        <input type="text" value={reason} maxLength={CLOSE_REASON_MAX} onChange={(e) => setReason(e.target.value)} disabled={asking}
          autoFocus={!!preset}
          placeholder={preset === "no-risk" ? "e.g. the 2025 return names the other firm as related" : "e.g. The firm sent the agreement behind the payments"} />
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
          <button type="button" className="btn ghost" onClick={() => { setOpen(false); onCancel?.(); }}>{preset ? "Cancel" : "Not now"}</button>
        </div>
      )}
    </form>
  );
}

export type { Closed };
