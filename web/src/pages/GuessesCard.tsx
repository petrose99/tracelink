import { useEffect, useState } from "react";
import { caseGuesses, type CaseGuess, type CaseGuesses } from "../data";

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

  const ask = async () => {
    setBusy(true);
    setErr(null);
    const r = await caseGuesses(firm, true);
    setBusy(false);
    if (r.ok) setD(r.data);
    else setErr(r.message);
  };

  const run = d?.run;
  const scripted = run ? run.mode === "scripted" : !d?.agent?.live;
  const gs = d?.guesses ?? [];
  return (
    <section className="card stack-sm" aria-labelledby="guess-h" aria-busy={busy}>
      <h2 id="guess-h" style={{ fontSize: 20 }}>Links the agent suggests</h2>
      <p className="small">
        The agent may suggest links the company register does not show, such as an undeclared owner. Each suggestion is a guess
        kept with this case only, never a record. Tracelink shows what the checks would find if it were true. You decide.
      </p>
      {err && <p className="small" role="alert">{err}</p>}
      {d && d.copy !== "sealed" && (
        <div className="row">
          <button type="button" className="btn" onClick={ask} disabled={busy}>
            {busy ? "The agent is reading the case copy…" : gs.length ? "Ask the agent again" : "Ask the agent for suggestions"}
          </button>
          <span className="small muted">{scripted ? "Scripted for this demo (no model key)." : `Model: ${run?.model ?? d.agent?.model}`}</span>
        </div>
      )}
      {d?.copy === "sealed" && <p className="small muted">The case copy is sealed: no more suggestions can be added.</p>}
      <div role="status" className="small">
        {run && <>{run.made.length === 0 && gs.length > 0
          ? `No new suggestions: ${gs.length === 1 ? "the one below is" : `the ${gs.length} below are`} already on this case.`
          : run.summary || `${run.made.length} suggestion${run.made.length === 1 ? "" : "s"} stored.`}{run.note ? ` ${run.note}` : ""}</>}
      </div>
      {gs.map((g) => (
        <article key={g.guessId} className="stack-sm guess" aria-labelledby={`${g.guessId}-h`}>
          <h3 id={`${g.guessId}-h`} style={{ fontSize: 17 }}>{what(g)}</h3>
          {g.whatIf.gone.length > 0 && (
            <p className="small guess-warn"><strong>Careful:</strong> if accepted, this guess would make a finding go away. Check the records first.</p>
          )}
          <p className="small">Agent's reason: “{g.reason}”</p>
          <Findings g={g} />
          <p className="small">Rests on: <span className="mono">{g.refs.join(", ")}</span></p>
          <p className="note-line">
            {g.guessId}, suggested by {g.by}, {short(g.at)}. A guess, not a record: no check, search or brief uses it.
          </p>
        </article>
      ))}
      {run && run.refused.length > 0 && (
        <details>
          <summary className="small">{run.refused.length} suggestion{run.refused.length === 1 ? "" : "s"} not kept (Tracelink refused {run.refused.length === 1 ? "it" : "them"})</summary>
          <ul className="plain small stack-sm" style={{ marginTop: 6 }}>
            {run.refused.map((x, i) => <li key={i}><span className="mono">{x.a} → {x.b}</span>: {x.error}</li>)}
          </ul>
        </details>
      )}
    </section>
  );
}
