import { useEffect, useState } from "react";
import { caseCopy, caseGuesses, decideGuess, refreshCopy, weighMatch, type CaseGuess, type CaseGuesses, type CaseMatches, type GuessRecord, type MatchReason } from "../data";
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

const kindWord = (k: string) => k === "Taxpayer" ? "one firm" : k === "Person" ? "one person" : "one party abroad";
const signed = (x: number) => `${x >= 0 ? "+" : "\u2212"}${Math.abs(x).toFixed(2)}`;

/** Field by field: what each field added to the match weight, and the starting weight, so the parts add up. */
function MatchWhy({ reasons, start, weight }: { reasons: MatchReason[]; start: number; weight: number }) {
  return (
    <table className="match-why small">
      <caption className="sr-only">How the match weight adds up</caption>
      <tbody>
        {reasons.map((r) => (
          <tr key={r.field}><th scope="row">{r.field}</th><td>{r.level}</td><td className="num">{signed(r.weight)}</td></tr>
        ))}
        <tr><th scope="row">starting point</th><td>before any field is compared: a second entry for one person is rare</td><td className="num">{signed(start)}</td></tr>
        <tr className="match-total"><th scope="row">weight</th><td></td><td className="num">{weight.toFixed(2)}</td></tr>
      </tbody>
    </table>
  );
}

/** Record-linkage matches in the case copy at or above the officer's cutoff (tracelink/matches.cypher). No model. */
function Matches({ firm, m, open, onData }: { firm: string; m: CaseMatches; open: boolean; onData: (d: CaseGuesses) => void }) {
  const [cut, setCut] = useState(String(m.cutoff));
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { setCut(String(m.cutoff)); }, [m.cutoff]);
  const list = async (c: number | null) => {
    setBusy(true); setErr(null);
    const r = await caseGuesses(firm, false, undefined, undefined, c);
    setBusy(false);
    if (r.ok) onData(r.data); else setErr(r.message);
  };
  const weigh = async (a: string, b: string) => {
    setBusy(true); setErr(null);
    const r = await weighMatch(firm, a, b, m.cutoff);
    setBusy(false);
    if (r.ok) onData(r.data); else setErr(r.message);
  };
  const off = m.cutoff !== m.default;
  return (
    <div className="stack-sm matches" aria-busy={busy}>
      <h3 id="match-h" style={{ fontSize: 17 }}>Entries that may be one: record linkage</h3>
      <p className="small">
        Record linkage compares register entries field by field (such as name and home address) and gives each pair a weight: the higher, the likelier they are one.
        Pairs at or above the cutoff are listed here. No model takes part; each line shows what every field added.
      </p>
      <form className="row match-cut" onSubmit={(e) => { e.preventDefault(); const n = Number(cut); if (Number.isFinite(n)) list(n); }}>
        <label className="field small" htmlFor={`${firm}-cut`}>Cutoff (weight)</label>
        <input id={`${firm}-cut`} type="number" inputMode="decimal" step={0.25} min={m.floor} max={30} value={cut}
          onChange={(e) => setCut(e.target.value)} style={{ width: "7em" }} aria-describedby={`${firm}-cut-note`} />
        <button type="submit" className="btn" disabled={busy}>List</button>
        {off && <button type="button" className="btn" disabled={busy} onClick={() => list(null)}>Back to {m.default.toFixed(2)}</button>}
      </form>
      <p id={`${firm}-cut-note`} className="note-line">
        The linkage run ({m.settings}) set {m.default.toFixed(2)} before anyone looked at the results. Changing it changes this list for you, never a record.
      </p>
      {err && <p role="alert" className="small guess-warn">{err}</p>}
      <div role="status" className="small">
        {m.rows.length === 0 ? `No pair in this case copy reaches ${m.cutoff.toFixed(2)}.`
          : `${m.rows.length} pair${m.rows.length === 1 ? "" : "s"} at or above ${m.cutoff.toFixed(2)}.`}
      </div>
      {m.rows.map((r) => (
        <article key={r.a + r.b} className="stack-sm match" aria-label={`${r.aWritten ?? r.a} and ${r.bWritten ?? r.b}`}>
          <p className="small"><strong>{r.aWritten ?? r.aName ?? r.a}</strong> <span className="mono muted">{r.a}</span> and{" "}
            <strong>{r.bWritten ?? r.bName ?? r.b}</strong> <span className="mono muted">{r.b}</span> may be {kindWord(r.kind)}</p>
          <MatchWhy reasons={r.reasons} start={r.start} weight={r.weight} />
          {r.guessId ? <p className="small">Weighed below as <a href={`#${r.guessId}-h`}>{r.guessId}</a>.</p>
            : open && <div className="row"><button type="button" className="btn" disabled={busy} onClick={() => weigh(r.a, r.b)}>See what the checks would find</button>
              <span className="small muted">Adds it to the suggestions below, where you decide.</span></div>}
        </article>
      ))}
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
    // The case page opens the copy as it loads; if this asks first, open it here too (opening twice keeps one copy),
    // so the record-linkage matches in the copy are listed without asking the agent.
    caseGuesses(firm).then(async (r) => {
      if (live && r.ok && r.data.copy === "none" && (await caseCopy(firm, "open")).ok) r = await caseGuesses(firm);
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
  const gs = d?.guesses ?? [];
  const agentGs = gs.filter((g) => g.source !== "linkage");     // record-linkage suggestions are not the agent's
  const scripted = run ? run.mode === "scripted" : (agentGs.length ? agentGs.every((g) => g.by.startsWith("scripted")) : !d?.agent?.live);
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
            {agentGs.length ? "Ask the agent again" : "Ask the agent for suggestions"}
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
      {d?.matches && <Matches firm={firm} m={d.matches} open={d.copy === "open"} onData={(x) => setD((old) => ({ ...x, run: old?.run }))} />}
      {d?.matches && gs.length > 0 && <h3 style={{ fontSize: 17 }}>Suggestions to decide</h3>}
      {gs.map((g) => (
        <article key={g.guessId} className="stack-sm guess" aria-labelledby={`${g.guessId}-h`}>
          <h3 id={`${g.guessId}-h`} tabIndex={-1} style={{ fontSize: 17 }}>{what(g)}</h3>
          {g.whatIf.gone.length > 0 && (
            <p className="small guess-warn"><strong>Careful:</strong> if accepted, this guess would make a finding go away. Check the records first.</p>
          )}
          {g.source === "linkage" && g.matchReasons
            ? <><p className="small">Why record linkage suggests it (weight {g.matchWeight?.toFixed(2)}, cutoff {g.matchCutoff?.toFixed(2)}):</p>
                <MatchWhy reasons={g.matchReasons.reasons} start={g.matchReasons.start} weight={g.matchWeight ?? 0} /></>
            : <p className="small">{g.by.startsWith("scripted") ? "Scripted reason" : "Agent's reason"}: “{g.reason}”</p>}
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
