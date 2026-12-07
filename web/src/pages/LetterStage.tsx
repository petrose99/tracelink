import { useEffect, useMemo, useState } from "react";
import { caseGuesses, letterStep, type Brief, type CaseFile, type CaseGuess } from "../data";
import { briefAsks } from "../letter";
import { buildLetter, dayWords, HEADINGS, letterText, lookWaiting, lookWords, namesOf, signOffChecks, withDue, type LetterDraft, type LetterState } from "../letterStage";
import { SecondLookOfficer, SecondLookReview, useLookLink } from "./SecondLook";

const MADE_UP = "MADE-UP CASE: NOT FOR SENDING\n\n";

/** The Letter stage in Next step (4zv part 2): the information request drafted from the case brief in six headed
 * parts, four checks before sign-off, then "Mark as sent" with the answer date 28 days on. Signed text is read-only
 * until "Change the letter", which clears the sign-off. */
export function LetterStage({ c, firm, briefed, letter, setLetter, sealed, toBrief }: {
  c: CaseFile; firm: string; briefed: Brief | null; letter: LetterState | null; setLetter: (l: LetterState) => void;
  sealed: boolean; toBrief: (e: React.MouseEvent) => void;
}) {
  const asks = useMemo(() => briefAsks(briefed), [briefed]);
  const [off, setOff] = useState<Set<number>>(new Set());
  const [draft, setDraft] = useState<LetterDraft | null>(null);
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState(false);
  const [guesses, setGuesses] = useState<CaseGuess[]>([]);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [shown, setShown] = useState(false);
  const lookLink = useLookLink();

  useEffect(() => { setOff(new Set()); setEditing(false); }, [briefed]);
  // The questions and "What to send" follow the ticks; the officer's edits to the other parts stay.
  useEffect(() => {
    if (!briefed) { setDraft(null); return; }
    const fresh = buildLetter(c.ref, firm, briefed, c.hits, asks.filter((_, i) => !off.has(i)));
    setDraft((d) => (d && d.to === fresh.to ? { ...d, questions: fresh.questions, send: fresh.send } : fresh));
  }, [briefed, off, asks, c.ref, c.hits, firm]);
  useEffect(() => { setDraft(null); setOpen(false); setShown(false); setErr(null); }, [firm]);
  useEffect(() => {
    if (!open || sealed) return;
    let live = true;
    caseGuesses(firm).then((r) => { if (live && r.ok) setGuesses(r.data.guesses); });
    return () => { live = false; };
  }, [open, firm, sealed]);

  const st = letter?.state ?? "draft";
  const step = async (action: "signoff" | "change" | "sent") => {
    setBusy(true); setErr(null);
    const r = await letterStep(firm, action === "signoff" && draft ? { action, text: letterText(draft) } : { action });
    setBusy(false);
    if (!r.ok) { setErr(r.message); return; }
    setLetter(r.data);
    if (action === "change") { setOpen(true); setEditing(true); }
    if (action === "signoff") { setEditing(false); setShown(false); }
  };

  const stages = (
    <ol className="letter-stages small" aria-label="Where the letter stands">
      <li className={st === "draft" ? "now" : "done"}>Letter: {st === "draft" ? "draft" : st === "signed" ? "signed off" : "sent"}</li>
      <li className={st === "sent" ? "now" : ""}>Answer: {st === "sent" && letter?.due ? `due ${dayWords(letter.due)}` : "after it is sent"}</li>
      <li className={sealed ? "done" : ""}>Outcome: {sealed ? "closed" : "close the case below"}</li>
    </ol>
  );

  if (st !== "draft" && letter) {
    const text = withDue(letter.text ?? "", st === "sent" ? letter.due : null);
    const waits = st === "signed" ? lookWaiting(letter) : null;
    const lk = letter.look ?? "none";
    if (lookLink && st === "signed" && !sealed && lk === "asked")
      return <SecondLookReview firm={firm} firmName={(briefed && namesOf(briefed)[firm]) || /^Dear (.+),$/m.exec(letter.text ?? "")?.[1] || firm} letter={letter} setLetter={setLetter} />;
    return (
      <div className="stack-sm letter-stage">
        {lookLink && st === "signed" && lk !== "asked" && <p className="small" role="status">No second look is waiting on this letter now: {lookWords(letter)}.</p>}
        {stages}
        <p className="small" role="status">
          Letter signed off by {letter.signedBy}, {dayWords(letter.signedAt)} · fingerprint <span className="mono">{String(letter.sha).slice(0, 8)}</span>.
          {st === "sent" && <> Marked sent {dayWords(letter.sentAt)}; please answer by <strong>{dayWords(letter.due)}</strong>.</>}
        </p>
        {st === "sent" && lk === "agreed" && <p className="small">Second look: {letter.lookBy}, {dayWords(letter.lookAt)}: agreed.</p>}
        {st === "sent" && lk === "waived" && <p className="small">No second look: &ldquo;{letter.noLook}&rdquo; ({letter.noLookBy}, {dayWords(letter.noLookAt)}).</p>}
        <div className="row">
          <button type="button" className="btn ghost" aria-expanded={shown} aria-controls="signed-letter" onClick={() => setShown(!shown)}>{shown ? "Hide the letter" : "Open the letter"}</button>
        </div>
        {shown && <div className="letter" id="signed-letter" tabIndex={0} aria-label="The letter as signed off, made-up case: not for sending">{MADE_UP + text}</div>}
        {!sealed && st === "signed" && (
          <>
            <SecondLookOfficer pageRef={c.ref} firm={firm} letter={letter} setLetter={setLetter} />
            <div className="row">
              {lk !== "stopped" && lk !== "change" && (
                <button type="button" className="btn primary" aria-disabled={!!waits || busy} aria-describedby={waits ? "send-waits" : undefined}
                  onClick={() => { if (!waits && !busy) step("sent"); }}>Mark as sent</button>
              )}
              <button type="button" className={lk === "change" || lk === "stopped" ? "btn primary" : "btn ghost"} onClick={() => step("change")} disabled={busy}>Change the letter</button>
            </div>
            {waits && lk !== "stopped" && lk !== "change" ? <p className="note-line" id="send-waits">Before it is sent: {waits}.</p>
              : lk !== "stopped" && lk !== "change" && <p className="note-line">Marking it sent fills in the answer date, 28 days from today. The fingerprint stays the same.</p>}
          </>
        )}
        {letter.inBrowser && <p className="note-line">Kept in this browser&rsquo;s local storage, not on a server.</p>}
        {err && <p className="small" role="alert">Not done: {err}</p>}
      </div>
    );
  }

  if (sealed) return null;
  if (!briefed)
    return (
      <div className="stack-sm letter-stage">
        {stages}
        <p className="small read-first"><a href={`#/case/${c.ref}`} onClick={toBrief}>Read the case brief first</a></p>
        <p className="note-line">The information request is built from the case brief.</p>
      </div>
    );

  const checks = signOffChecks(draft, briefed, guesses);
  const ready = checks.every((k) => k.ok);
  const who = briefed.mode === "agent" ? "drafted by an agent" : "written from the checks";
  const edit = (k: "why" | "send" | "lawful" | "next", v: string) => setDraft((d) => (d ? { ...d, [k]: v } : d));
  const editQ = (i: number, patch: Partial<LetterDraft["questions"][number]>) =>
    setDraft((d) => (d ? { ...d, questions: d.questions.map((q, j) => (j === i ? { ...q, ...patch } : q)) } : d));
  return (
    <div className="stack-sm letter-stage">
      {stages}
      <div className="row">
        <button type="button" className="btn primary" aria-expanded={open} aria-controls="draft-letter" onClick={() => setOpen(!open)}>Draft information request</button>
      </div>
      {open && draft && (
        <div className="stack-sm" id="draft-letter">
          <p className="row"><span className="badge outline">Made-up case: not for sending</span></p>
          {asks.length > 0 && (
            <fieldset className="letter-asks">
              <legend className="small"><strong>Questions from the case brief</strong> ({who}; check each before sending)</legend>
              {asks.map((a, i) => (
                <div key={i} className="letter-ask-row">
                  <label className="letter-ask small">
                    <input type="checkbox" checked={!a.blocked && !off.has(i)} disabled={a.blocked} aria-describedby={a.marks?.length ? `letter-mark-${i}` : undefined}
                      onChange={() => setOff((o) => { const n = new Set(o); if (n.has(i)) n.delete(i); else n.add(i); return n; })} />
                    <span>{a.question}</span>
                  </label>
                  {a.marks && a.marks.length > 0 && (
                    <p className="small wording-mark" id={`letter-mark-${i}`}>
                      <span className="badge amber">Wording</span>{" "}
                      {a.blocked
                        ? "Kept out of the letter: this question judges the firm, and the letter asks for facts and documents only."
                        : a.marks.map((m, j) => <span key={m.rule}>{j ? " " : ""}{m.title}. {m.reason}</span>)}
                    </p>
                  )}
                </div>
              ))}
            </fieldset>
          )}
          {editing ? (
            <div className="stack-sm letter-edit">
              <p className="note-line">Change the words under any heading. The headings stay, and the answer date is filled in when the letter is sent.</p>
              <label className="small stack-sm"><strong>{HEADINGS[0]}</strong><textarea value={draft.why} onChange={(e) => edit("why", e.target.value)} rows={5} /></label>
              <fieldset className="letter-qs stack-sm">
                <legend className="small"><strong>{HEADINGS[1]}</strong></legend>
                {draft.questions.map((q, i) => (
                  <div key={i} className="stack-sm letter-q">
                    <label className="small stack-sm">Question {i + 1}<textarea value={q.text} onChange={(e) => editQ(i, { text: e.target.value })} rows={2} /></label>
                    <ul className="plain letter-recs">
                      {q.records.map((r) => (
                        <li key={r.id}>
                          <label className="letter-ask small">
                            <input type="checkbox" checked={!q.off.includes(r.id)}
                              onChange={() => editQ(i, { off: q.off.includes(r.id) ? q.off.filter((x) => x !== r.id) : [...q.off, r.id] })} />
                            <span>{r.words}{!r.seen && <> <span className="badge amber">{r.owner ? `${r.owner}${r.owner.endsWith("s") ? "'" : "'s"} record` : "Not this firm's"}</span></>}</span>
                          </label>
                        </li>
                      ))}
                    </ul>
                  </div>
                ))}
              </fieldset>
              <label className="small stack-sm"><strong>{HEADINGS[2]}</strong><textarea value={draft.send} onChange={(e) => edit("send", e.target.value)} rows={3} /></label>
              <label className="small stack-sm"><strong>{HEADINGS[3]}</strong><textarea value={draft.lawful} onChange={(e) => edit("lawful", e.target.value)} rows={4} /></label>
              <p className="small"><strong>{HEADINGS[4]}</strong><br />28 days after the letter is marked sent.</p>
              <label className="small stack-sm"><strong>{HEADINGS[5]}</strong><textarea value={draft.next} onChange={(e) => edit("next", e.target.value)} rows={3} /></label>
            </div>
          ) : (
            <div className="letter" tabIndex={0} aria-label="Draft information request, made-up case: not for sending">{MADE_UP + letterText(draft)}</div>
          )}
          <div className="row">
            <button type="button" className="btn ghost" aria-pressed={editing} onClick={() => setEditing(!editing)}>{editing ? "Show the letter" : "Edit the text"}</button>
          </div>
          <div className="stack-sm letter-checks" aria-labelledby="signoff-h">
            <h3 id="signoff-h" className="h-small">Before you sign off</h3>
            <ul className="plain">
              {checks.map((k) => (
                <li key={k.key} className={k.ok ? "ok" : "fail"}>
                  <span aria-hidden="true">{k.ok ? "✓" : "✗"}</span>{" "}
                  <span><span className="sr-only">{k.ok ? "Done: " : "Not yet: "}</span>{k.label}</span>
                  {k.fails.length > 0 && <ul className="plain small">{k.fails.map((f, j) => <li key={j}>{f}</li>)}</ul>}
                </li>
              ))}
            </ul>
            <div className="row">
              <button type="button" className="btn primary" aria-disabled={!ready || busy} aria-describedby={ready ? undefined : "signoff-why"}
                onClick={() => { if (ready && !busy) step("signoff"); }}>Sign off the letter</button>
              {!ready && <span className="small muted" id="signoff-why">Fix the items marked ✗ first.</span>}
            </div>
          </div>
          {err && <p className="small" role="alert">Not done: {err}</p>}
        </div>
      )}
    </div>
  );
}
