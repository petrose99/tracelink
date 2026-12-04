import { useEffect, useState } from "react";
import { caseGuesses, decideGuess, refreshCopy, type CaseGuess, type CaseGuesses, type GuessRecord } from "../data";
import { AgentError, AgentWait, useAgentCall, usageWords } from "../agentWait";

const short = (s: string) => s.replace("T", " ").replace(/:\d\dZ$/, " UTC");

function what(g: CaseGuess): string {
  const a = g.aName ?? g.a, b = g.bName ?? g.b;
  if (g.kind === "same") {
    const one = g.a.startsWith("NV-T-") ? "one firm" : g.a.startsWith("NV-P-") ? "one person" : "one party";
    return `${a} and ${b} may be ${one}`;
  }
  return ({
    DIRECTS: `${a} may also be a director of ${b}`,
    OWNS: `${a} may own part of ${b}`,
    HOLDS: `${a} may hold bank account ${g.b}`,
    LOCATED_AT: `${a} may be at ${b}`,
  } as Record<string, string>)[g.type ?? ""] ?? `${a} → ${b}`;
}

function Findings({ g }: { g: CaseGuess }) {
  const rows = [...g.whatIf.added.map((h) => ["Also raised", h] as const), ...g.whatIf.gone.map((h) => ["No longer raised", h] as const)];
  return (
    <div className="stack-sm">
      <p className="small">
        <strong>If it were true</strong> (worked out by Tracelink, not by the agent){rows.length ? ":" : ": the nine checks would find the same as without it."}
      </p>
      {rows.length > 0 && (
        <ul className="plain small stack-sm">
          {rows.map(([label, h]) => (
            <li key={label + h.check + h.members.join("+")}>
              <strong>{label}:</strong> {h.check} {h.title}, {h.names.join(" and ")}
              {h.why && <span className="muted"> ({h.why})</span>}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}


function RecordCard({ id, rec, onOpen }: { id: string; rec: GuessRecord | undefined; onOpen: () => void }) {
  return (
    <details className="guess-rec" onToggle={(e) => { if ((e.currentTarget as HTMLDetailsElement).open) onOpen(); }}>
      <summary className="small guess-rec-sum">
        <span>{!rec ? "Not in the case copy" : rec.links?.length
          ? `${rec.kind}: ${rec.links[0].fromName ?? rec.links[0].from} → ${rec.links[0].toName ?? rec.links[0].to}`
          : `${rec.kind}${rec.values.amount ? `, ${Number(rec.values.amount).toLocaleString("en-US")} ${rec.values.currency ?? ""}` : rec.values.label ? `: ${rec.values.label}` : ""}`}</span>
        <span className="mono muted guess-rec-id">{id}</span>
      </summary>
      {rec?.links?.map((l, i) => (
        <p key={i} className="small">{l.fromName ?? l.from} <span className="mono">{l.type}</span> {l.toName ?? l.to}</p>
      ))}
      {rec && Object.keys(rec.values).length > 0 && (
        <dl className="guess-vals small">
          {Object.entries(rec.values).map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}
        </dl>
      )}
    </details>
  );
}

const ruled = (g: CaseGuess) => g.kind === "same" ? `${g.a} is not ${g.b}`
  : `${g.a} ${({ DIRECTS: "does not direct", OWNS: "does not own part of", HOLDS: "does not hold", LOCATED_AT: "is not at" } as Record<string, string>)[g.type ?? ""] ?? "is not linked to"} ${g.b}`;

/** "Show the Cypher" for the why-not lines: each line comes from one file in review/why-not/, run on the case copy. */
function WhyNotCypher({ from, queries }: { from: string[]; queries: Record<string, string> }) {
  if (!from.length) return null;
  return (
    <details className="hit-more">
      <summary>Show the Cypher</summary>
      <div className="stack-sm">
        <p className="small">
          Each line above is one query in Tracelink's review/why-not folder, run on this case's copy with the guess's two
          records as $a and $b. A query that returns no row adds no line.
        </p>
        {from.map((n) => (
          <div key={n} className="stack-sm">
            <p className="small"><code>review/why-not/{n}.cypher</code></p>
            <pre className="rel-cypher-code" tabIndex={0} aria-label={`Cypher of review/why-not/${n}.cypher`}>{queries[n]}</pre>
          </div>
        ))}
      </div>
    </details>
  );
}

/** The officer's part: what argues against the guess, the records to open, and accept or reject with a reason. */
function Decide({ firm, g, records, queries, open, onDone }: { firm: string; g: CaseGuess; records: Record<string, GuessRecord>;
  queries: Record<string, string>; open: boolean;
  onDone: (d: CaseGuesses) => void }) {
  const [seen, setSeen] = useState<string[]>([]);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [changed, setChanged] = useState<{ id: string; state: string }[] | null>(null);
  const left = g.refs.filter((r) => !seen.includes(r)).length;
  const id = g.guessId;
  const send = async (decision: "accept" | "reject") => {
    setBusy(true); setErr(null);
    const r = await decideGuess(firm, { guessId: id, decision, reason, seen });
    setBusy(false);
    if (r.ok) { setChanged(null); onDone(r.data); return; }
    setErr(r.message);
    setChanged(r.changed ?? null);
  };
  const getChanges = async () => {
    setBusy(true);
    const r = await refreshCopy(firm);
    if (!r.ok) { setBusy(false); setErr(r.message); return; }
    const d = await caseGuesses(firm);
    setBusy(false);
    setSeen([]); setChanged(null); setErr(null);
    if (d.ok) onDone(d.data);
  };
  const decided = g.status === "accepted" || g.status === "rejected";
  return (
    <div className="stack-sm">
      <div className="guess-against">
        <p className="small"><strong>What argues against it</strong></p>
        <ul className="small">{(g.whyNot ?? []).map((w) => <li key={w}>{w}</li>)}</ul>
        <WhyNotCypher from={(g.whyNotFrom ?? []).filter((n) => queries[n])} queries={queries} />
      </div>
      <div className="stack-sm">
        <p className="small"><strong>The records it rests on</strong>{!decided && open && <> (open each one before accepting: {g.refs.length - left} of {g.refs.length} opened)</>}</p>
        {g.refs.map((r) => <RecordCard key={r} id={r} rec={records[r]} onOpen={() => setSeen((s) => s.includes(r) ? s : [...s, r])} />)}
      </div>
      {decided ? (
        <div className={`guess-decided ${g.status}`} role="note">
          <p className="small"><strong>{g.status === "accepted" ? "Accepted" : "Rejected"}</strong> by {g.decidedBy === "officer on this computer" ? "you (the officer on this computer)" : g.decidedBy}, {short(g.decidedAt ?? "")}: “{g.decisionReason}”</p>
          {g.status === "rejected" && (
            <p className="small">Written to the review ledger as <strong>{ruled(g)}</strong>. This is a fact about two records, not a mark
              against anyone. The agent cannot suggest it again, on this case or any other.</p>
          )}
          {g.status === "accepted" && <p className="small">Written to the review ledger. It stays a guess on this case copy: the register itself is not changed here.</p>}
        </div>
      ) : open && (
        <form className="guess-decide stack-sm" onSubmit={(e) => e.preventDefault()}>
          <label className="field small" htmlFor={`${id}-why`}>Your reason, one line (needed to accept or reject)</label>
          <input id={`${id}-why`} type="text" value={reason} maxLength={240} onChange={(e) => setReason(e.target.value)}
            placeholder={g.kind === "same" ? "e.g. different tax numbers, addresses and accounts" : "e.g. the register shows no such director"} />
          <div className="row">
            <button type="button" className="btn primary" disabled={busy || left > 0 || !reason.trim()} aria-describedby={`${id}-hint`} onClick={() => send("accept")}>Accept</button>
            <button type="button" className="btn" disabled={busy || !reason.trim()} aria-describedby={`${id}-hint`} onClick={() => send("reject")}>Reject</button>
            <span id={`${id}-hint`} className="small muted">
              {left > 0 ? `Open the ${left === g.refs.length ? "" : "other "}${left} record${left === 1 ? "" : "s"} above to accept.` : !reason.trim() ? "Write a reason to decide." : ""}
            </span>
          </div>
          {err && (
            <div role="alert" className="small guess-warn">
              {changed ? <>
                <strong>Records changed since the copy:</strong> {changed.map((c) => `${c.id} (${c.state})`).join(", ")}. The decision waits.{" "}
                <button type="button" className="btn" onClick={getChanges} disabled={busy}>Get changes</button>
              </> : err}
            </div>
          )}
        </form>
      )}
    </div>
  );
}

/** The agent's suggested links on the case copy: guesses, never records; Tracelink says what each would change. */
export function GuessesCard({ firm }: { firm: string }) {
  const [d, setD] = useState<CaseGuesses | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let live = true;
    setD(null);
    setErr(null);
    caseGuesses(firm).then((r) => {
      if (!live) return;
      if (r.ok) setD(r.data);
      else setErr(r.message);
    });
    return () => { live = false; };
  }, [firm]);

  const call = useAgentCall();
  const ask = async () => {
    setBusy(true);
    setErr(null);
    const { ticket, signal } = call.start();
    const r = await caseGuesses(firm, true, ticket, signal);
    call.done();
    setBusy(false);
    if (r.ok) setD(r.data);
    else setErr(r.message);
  };

  const run = d?.run;
  const scripted = run ? run.mode === "scripted" : (d?.guesses?.length ? d.guesses.every((g) => g.by.startsWith("scripted")) : !d?.agent?.live);
  const gs = d?.guesses ?? [];
  const isRuled = (x: { error: string }) => x.error.startsWith("an officer ruled");
  const pairOf = (k: string, a: string, b: string) => k === "same" ? [a, b].sort().join("|") : `${a}>${b}`;
  const shown = new Set(gs.filter((g) => g.status === "rejected").map((g) => pairOf(g.kind, g.a, g.b)));
  const blocked = run?.refused.filter(isRuled).filter((x) => !shown.has(pairOf(x.kind, x.a, x.b))) ?? [];
  const other = run?.refused.filter((x) => !isRuled(x)) ?? [];
  return (
    <section className="card stack-sm" aria-labelledby="guess-h" aria-busy={busy}>
      <h2 id="guess-h" style={{ fontSize: 20 }}>Links the agent suggests</h2>
      <p className="small">
        Links the company register does not show, such as an undeclared owner: each one a guess you open and decide.
      </p>
      <details className="how">
        <summary>How this works</summary>
        <p className="small">
          Each suggestion is a guess kept with this case only, never a record. Tracelink shows what the checks would find if it
          were true and what argues against it. You open the records and decide; a rejected guess cannot be suggested again.
        </p>
      </details>
      {err && <AgentError message={err} busy={busy} onRetry={ask} />}
      {d && d.copy !== "sealed" && (
        <div className="row">
          <button type="button" className="btn" onClick={ask} disabled={busy}>
            {gs.length ? "Ask the agent again" : "Ask the agent for suggestions"}
          </button>
          {busy ? <AgentWait call={call} doing="The agent is reading the case copy…" />
            : <span className="small muted">{run?.fallback || run?.note?.startsWith("No model answered")
              ? (run.note?.startsWith("No model answered") ? "The model did not answer, so these are the scripted suggestions for this demo."
                : "The model gave no suggestions, so these are the scripted suggestions for this demo.")
            : scripted ? "Scripted for this demo (no model key)." : `Model: ${run?.model ?? d.agent?.model}`}</span>}
        </div>
      )}
      {d?.copy === "sealed" && <p className="small muted">The case copy is sealed: no more suggestions can be added.</p>}
      <div role="status" className="small">
        {run && <>{run.made.length === 0 && blocked.length > 0
          ? `No new suggestions: Tracelink refused ${blocked.length === 1 ? "one" : blocked.length} an officer had already ruled out.`
          : run.made.length === 0 && run.refused.some(isRuled) && gs.length > 0
          ? "No new suggestions: the one below was already decided."
          : run.made.length === 0 && gs.length > 0
          ? `No new suggestions: ${gs.length === 1 ? "the one below is" : `the ${gs.length} below are`} already on this case.`
          : run.summary || `${run.made.length} suggestion${run.made.length === 1 ? "" : "s"} stored.`}{run.note && !run.fallback && !run.note.startsWith("No model answered") ? ` ${run.note}` : ""}
          {usageWords(run.usage) ? ` This run: ${usageWords(run.usage)}.` : ""}</>}
      </div>
      {gs.map((g) => (
        <article key={g.guessId} className="stack-sm guess" aria-labelledby={`${g.guessId}-h`}>
          <h3 id={`${g.guessId}-h`} style={{ fontSize: 17 }}>{what(g)}</h3>
          {g.whatIf.gone.length > 0 && (
            <p className="small guess-warn"><strong>Careful:</strong> if accepted, this guess would make a finding go away. Check the records first.</p>
          )}
          <p className="small">Agent's reason: “{g.reason}”</p>
          <Findings g={g} />
          <Decide firm={firm} g={g} records={d?.records ?? {}} queries={d?.whyNotQueries ?? {}} open={d?.copy === "open"} onDone={(x) => setD((old) => ({ ...x, run: old?.run }))} />
          <p className="note-line">
            {g.guessId}, suggested by {g.by}, {short(g.at)}. A guess, not a record: no check, search or brief uses it.
          </p>
        </article>
      ))}
      {blocked.length > 0 && (
        <div role="note" className="small guess-blocked">
          {blocked.map((x, i) => (
            <p key={i}><strong>Refused by Tracelink, not by the agent:</strong> {x.error.replace(/^an officer/, "An officer")}</p>
          ))}
        </div>
      )}
      {d?.ledger && (
        <p className="note-line">
          Review ledger: {d.ledger.decisions} decision{d.ledger.decisions === 1 ? "" : "s"} so far, kept in {d.ledger.file === "cases/ledger.jsonl" ? <span className="mono">cases/ledger.jsonl</span> : d.ledger.file} (lines are only ever added).
        </p>
      )}
      {other.length > 0 && (
        <details>
          <summary className="small">{other.length} suggestion{other.length === 1 ? "" : "s"} not kept (Tracelink refused {other.length === 1 ? "it" : "them"})</summary>
          <ul className="plain small stack-sm" style={{ marginTop: 6 }}>
            {other.map((x, i) => <li key={i}><span className="mono">{x.a} → {x.b}</span>: {x.error}</li>)}
          </ul>
        </details>
      )}
    </section>
  );
}
