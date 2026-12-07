import { Fragment, useEffect, useState } from "react";
import { useCaseClosed } from "../caseClosed";
import { caseExplanations, type CaseExplanations, type ExplLine, type Explanation } from "../data";
import { AgentError, AgentWait, useAgentCall, usageWords } from "../agentWait";

const secs = (ms: number) => `${(ms / 1000).toFixed(1)} s`;

function Refs({ refs }: { refs: string[] }) {
  const head = refs.slice(0, 3), rest = refs.slice(3);
  return (
    <span className="expl-refs">
      {head.map((r) => <span key={r} className="mono">{r}</span>)}
      {rest.length > 0 && (
        <details>
          <summary>{rest.length} more record{rest.length === 1 ? "" : "s"}</summary>
          {rest.map((r) => <span key={r} className="mono">{r}</span>)}
        </details>
      )}
    </span>
  );
}

function Lines({ lines, none }: { lines: ExplLine[]; none: string }) {
  if (!lines.length) return <p className="small muted">{none}</p>;
  return (
    <ul className="plain small stack-sm">
      {lines.map((l) => <li key={l.evidence}>{l.text} <Refs refs={l.refs} /></li>)}
    </ul>
  );
}

const guessWords = (e: Explanation, d: CaseExplanations) => {
  const g = e.guess!;
  const name = (i: string) => i === d.subject?.x ? d.subject.xName : i === d.subject?.o ? d.subject.oName : i;
  if (g.kind === "same") return `${name(g.a)} and ${name(g.b)} as one firm`;
  return g.type === "OWNS" ? `${name(g.a)} as an owner of ${name(g.b)}` : `${name(g.a)} as a director of ${name(g.b)}`;
};

function CopyLine({ e, d }: { e: Explanation; d: CaseExplanations }) {
  const c = e.checks;
  const changes = [...c.added.map((h) => `check ${h.check} (${h.title}) would also flag ${h.members.join(" and ")}`),
                   ...c.gone.map((h) => `check ${h.check} (${h.title}) would no longer flag ${h.members.join(" and ")}`)];
  return (
    <p className="note-line">
      {e.guess ? <>On its copy Tracelink added {guessWords(e, d)}, as a guess. </> : <>Nothing added to its copy. </>}
      {changes.length ? <>The nine checks then: {changes.join("; ")}.</> : <>The nine checks find the same as on the case copy.</>}
    </p>
  );
}

/** "What the records say about each explanation": a few lawful and unlawful explanations, each tested on its own
 * throwaway copy of the case copy. No winner, no ranking, no score: the officer weighs them. */
export function ExplanationsCard({ firm }: { firm: string }) {
  const [d, setD] = useState<CaseExplanations | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const closed = !!useCaseClosed()?.sealed;   // 4zv: nothing new runs on a closed case

  useEffect(() => {
    let live = true;
    setD(null); setErr(null);
    caseExplanations(firm).then((r) => { if (live) { if (r.ok) setD(r.data); else setErr(r.message); } });
    return () => { live = false; };
  }, [firm]);

  const call = useAgentCall();
  const test = async () => {
    setBusy(true); setErr(null);
    const { ticket, signal } = call.start();
    const r = await caseExplanations(firm, true, ticket, signal);
    call.done();
    setBusy(false);
    if (r.ok) setD(r.data); else setErr(r.message);
  };

  const es = d?.explanations ?? [];
  const s = d?.subject;
  const scripted = !d?.by || d.by === "scripted";
  return (
    <section className="card stack-sm" aria-labelledby="expl-h" aria-busy={busy}>
      <h2 id="expl-h" style={{ fontSize: 20 }}>What the records say about each explanation</h2>
      <p className="small">
        A few lawful and unlawful reasons for the same records, each with the records for and against it; you weigh them.
      </p>
      <details className="how">
        <summary>How this works</summary>
        <p className="small">
          Tracelink tests each explanation on its own throwaway copy of this case's records, and lists the records for it, the
          records against it and what no record shows. It does not pick one.
        </p>
      </details>
      {err && <AgentError message={err} busy={busy} onRetry={test} />}
      <div className="row">
        {closed
          ? <span className="small muted">The case is closed, so nothing new is tested on it.</span>
          : <button type="button" className="btn" onClick={test} disabled={busy}>
              {d?.state === "done" ? "Test them again" : "Test the explanations"}
            </button>}
        {busy && <AgentWait call={call} doing="Testing each explanation on its own copy…" />}
        {!busy && d?.state === "done" && (
          <span className="small muted">
            {scripted ? (d.note?.startsWith("No model answered") ? "The model did not answer: the scripted list for this demo."
              : d.note ? "The model's pick could not be used: the scripted list for this demo."
              : d.agent?.live ? "Explanations from the scripted list." : "Explanations from the scripted list (no model key).")
              : `Named by the agent (${d.by}); tested by Tracelink.`}
            {usageWords(d.usage) ? ` ${usageWords(d.usage)}.` : ""}
          </span>
        )}
      </div>
      <div role="status" className="small">
        {d?.state === "done" && (es.length
          ? <>{d.copies} throwaway {d.copies === 1 ? "copy" : "copies"}, built and checked in {secs(d.ms ?? 0)}, then deleted{d.inBrowser ? " (in this browser)" : ""}.</>
          : d.note ?? "No explanation applies to this firm's records.")}
      </div>
      {s && es.length > 0 && (
        <>
          <p className="small">
            About <strong>{s.xName}</strong> and <strong>{s.oName}</strong> <span className="muted">({s.kind === "foreign" ? "a party abroad" : "another firm"}, {s.why}).</span>{" "}
            Listed in a fixed order, not ranked.
          </p>
          <table className="expl-table">
            <caption className="sr-only">Each explanation with the records for it, the records against it and what is missing</caption>
            <thead>
              <tr><th scope="col">Explanation</th><th scope="col">Records for it</th><th scope="col">Records against it</th><th scope="col">Not in the records</th></tr>
            </thead>
            <tbody>
              {es.map((e) => (
                <Fragment key={e.key}>
                <tr className="expl-row">
                  <th scope="row">
                    <span className={`expl-tag ${e.lawful ? "lawful" : "unlawful"}`}>{e.lawful ? "Lawful" : "Against the tax law"}</span>
                    <span className="expl-title">{e.title}</span>
                    {e.why && <span className="small muted">Agent: “{e.why}”</span>}
                  </th>
                  <td data-label="Records for it"><Lines lines={e.supports} none="None found." /></td>
                  <td data-label="Records against it"><Lines lines={e.contradicts} none="None found." /></td>
                  <td data-label="Not in the records">
                    {e.missing.length ? <ul className="plain small stack-sm">{e.missing.map((m) => <li key={m}>{m}</li>)}</ul> : <p className="small muted">Nothing noted.</p>}
                  </td>
                </tr>
                <tr className="expl-copy-row">
                  <td colSpan={4}>
                    <CopyLine e={e} d={d!} />
                    {e.dropped.length > 0 && <p className="note-line">{e.dropped.length} line{e.dropped.length === 1 ? "" : "s"} removed by the facts check.</p>}
                  </td>
                </tr>
                </Fragment>
              ))}
            </tbody>
          </table>
          <p className="note-line">
            Every line cites its records; {d.inBrowser ? "Relate in this browser" : "the server"} read them from each copy{es.some((e) => e.facts) ? " and the facts check confirmed each amount and count" : ""}.
            “None found” means no record Tracelink holds, not proof. To act on a link, use “Links the agent suggests” above: you decide there.
          </p>
        </>
      )}
    </section>
  );
}
