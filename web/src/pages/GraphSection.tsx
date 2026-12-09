import { isStaticSite } from "../relate/client";
import { useEffect, useState } from "react";
import { isRel } from "../checks";
import { loadGraphCase, loadGraphHealth, type CaseFile, type GraphAnswer, type GraphCase, type GraphNode } from "../data";
import { num } from "../format";

/* "In the graph": what the office store holds for this firm, read through the read-only API. Words only; the drawing
 * is in the Relationships section. The case file above stays complete without it. */

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

function period(p: number | null): string {
  if (p == null) return "";
  const y = Math.floor(p / 100), m = p % 100;
  return m >= 1 && m <= 12 ? `${MONTHS[m - 1]} ${y}` : String(y);
}

function span(first: number | null, last: number | null): string {
  if (first == null) return "";
  return first === last ? period(first) : `${period(first)} to ${period(last)}`;
}

/** The check ids this case file shows as fired. */
function shownIds(c: CaseFile): Set<string> {
  return new Set<string>(c.hits.map((h) => h.id));
}

export function GraphSection({ c }: { c: CaseFile }) {
  const [a, setA] = useState<GraphAnswer<GraphCase> | null>(null);
  useEffect(() => {
    setA(null);
    let live = true;
    loadGraphHealth().then((h) => {
      if (!live) return;
      if (h.state !== "ok") return setA(h.state === "error" ? h : { state: "off" });
      loadGraphCase(c.ref).then((x) => live && setA(x));
    });
    return () => { live = false; };
  }, [c.ref]);

  return (
    <section className="card stack-sm" aria-labelledby="graph-h" aria-busy={a === null}>
      <h2 id="graph-h">In the graph</h2>
      {a === null ? (
        <p className="muted" role="status">Reading the graph…</p>
      ) : a.state === "off" ? (
        <p className="muted">The graph is not connected on this machine. Nothing on this case depends on it.</p>
      ) : a.state === "absent" ? (
        <p className="muted">This firm is not in the graph yet.</p>
      ) : a.state === "error" ? (
        <p className="muted">The graph did not answer for this case ({a.message}).</p>
      ) : (
        <details className="fold">
          <summary>Show what the graph holds for this firm</summary>
          <div className="stack-sm"><GraphBody g={a.data} c={c} /></div>
        </details>
      )}
    </section>
  );
}

function GraphBody({ g, c }: { g: GraphCase; c: CaseFile }) {
  const shown = shownIds(c);
  const fired = g.fired ?? [];
  const known = (id: string) => isRel(id);
  const agree = fired.filter((id) => shown.has(id));
  const graphOnly = fired.filter((id) => !shown.has(id) && known(id));
  const outside = fired.filter((id) => !known(id));
  const fileOnly = g.fired ? [...shown].filter((id) => !fired.includes(id)).sort() : [];
  const total = g.records.reduce((n, r) => n + r.count, 0);
  const n = g.neighbours;

  return (
    <>
      <p className="muted">What the office store holds for this firm, {isStaticSite ? "read from it when this site was built." : "read from the store, opened read-only."}</p>

      <h3 className="h-small">Records</h3>
      {g.records.length === 0 ? (
        <p className="small">No records are linked to this firm in the graph.</p>
      ) : (
        <>
          <p className="small">{num(total)} records in {g.records.length} {g.records.length > 1 ? "kinds" : "kind"}.</p>
          <ul className="plain small">
            {g.records.map((r) => (
              <li key={r.kind}>
                <strong>{r.label}</strong>: {num(r.count)}{r.first != null && <span className="muted">, {span(r.first, r.last)}</span>}
              </li>
            ))}
          </ul>
        </>
      )}

      <h3 className="h-small">Checks run in the graph</h3>
      {g.fired === null ? (
        <p className="small">The graph's own run of the checks is not loaded on this machine.</p>
      ) : (
        <ul className="plain small">
          <li>
            {agree.length === 0 && shown.size === 0
              ? "No check fired, in the graph or on this case file."
              : agree.length > 0
                ? <>Fired in the graph and on this case file: {agree.map((id) => <span key={id} className="mono">{id} </span>)}</>
                : "None of the checks on this case file fired in the graph."}
          </li>
          {graphOnly.length > 0 && (
            <li>Fired in the graph but not on this case file: {graphOnly.map((id) => <span key={id} className="mono">{id} </span>)}<span className="muted">(a difference to look into)</span></li>
          )}
          {fileOnly.length > 0 && (
            <li>On this case file but not fired in the graph: {fileOnly.map((id) => <span key={id} className="mono">{id} </span>)}<span className="muted">(a difference to look into)</span></li>
          )}
          {outside.length > 0 && (
            <li className="muted">Also fired in the graph, outside the checks this app shows: {outside.join(", ")}.</li>
          )}
        </ul>
      )}

      <h3 className="h-small">Links to other parties</h3>
      {n.total === 0 ? (
        <p className="small">None. The records loaded so far name no other party for this firm.</p>
      ) : (
        <>
          <p className="small">
            {num(n.total)} linked {n.total > 1 ? "parties" : "party"}{n.more > 0 ? `; the ${n.shown} most relevant are listed, and ${num(n.more)} more` : ""}.
            {n.capped && " The graph holds more links than were read."}
          </p>
          <ul className="plain small">
            {n.nodes.map((x, i) => <li key={x.id ?? `n${i}`}><Neighbour x={x} /></li>)}
          </ul>
        </>
      )}
    </>
  );
}

function Neighbour({ x }: { x: GraphNode }) {
  const who = x.kind === "question" ? "An open question" : x.id ? <span className="mono">{x.id}</span> : "A party not yet matched to a taxpayer";
  return (
    <>
      {who}
      {x.hub && <span className="muted"> (a hub with {num(x.hubDegree)} links, not opened)</span>}
      {": "}
      {x.links.map((l) => `${l.label}${l.count > 1 ? ` ×${l.count}` : ""}${l.status !== "observed" ? ` (${l.status})` : ""}`).join(", ")}
      {x.fired && <span className="muted"> · a check fired on it</span>}
    </>
  );
}
