import { LANES, REL_ORDER, REL_READS } from "../checks";
import { Term } from "../components";
import type { Meta } from "../data";

/** R1–R9: the nine relationship checks, each a Cypher file run on the Relate store. Names, questions and what to rule
 *  out come from the server (meta.relChecks). */
export function ChecksPage({ meta }: { meta: Meta }) {
  const ids = REL_ORDER.filter((id) => meta.relChecks?.[id]);
  return (
    <div className="stack">
      <div className="page-head">
        <h1>The nine relationship checks</h1>
        <p className="lede">
          Each check is one Cypher query on the Relate graph. It looks for firms linked in a way their returns do not declare: a shared director,
          address, bank account, payee or agent, money that goes round in a circle, or money that passes straight through. A hit is a question to
          ask, not a finding. Every hit cites the records behind it.
        </p>
        <p className="note-line">
          A hit makes a <Term t="Group case">group case</Term>: {LANES.group.what}
        </p>
        <nav aria-label="Checks" className="toc">
          {ids.map((id) => (
            <a key={id} href={`#/checks/${id}`} className="badge outline" style={{ textDecoration: "none" }}>
              <span className="mono">{id}</span> {meta.relChecks![id]!.name}
            </a>
          ))}
        </nav>
      </div>

      <section className="problem" aria-labelledby="rel-checks-h">
        <h2 id="rel-checks-h" className="sr-only">Checks</h2>
        {ids.map((id) => {
          const r = meta.relChecks![id]!;
          return (
            <article key={id} className="card check-card" id={id} tabIndex={-1} aria-labelledby={`${id}-h`}>
              <div className="stack-sm" style={{ gap: 10 }}>
                <h3 id={`${id}-h`}><span className="mono">{id}</span> {r.name}</h3>
                {r.asks && <p>{r.asks}</p>}
                <dl className="kv">
                  <dt>Reads</dt>
                  <dd>{REL_READS[id]}</dd>
                  {r.ruleOut && r.ruleOut.length > 0 && (
                    <>
                      <dt>Rule out first</dt>
                      <dd>{r.ruleOut.join("; ")}.</dd>
                    </>
                  )}
                  <dt>The query</dt>
                  <dd><span className="mono">checks/{id}.cypher</span></dd>
                  <dt>In this world</dt>
                  <dd>
                    {r.groups
                      ? <>Fired on {r.filers} {r.filers === 1 ? "firm" : "firms"} in {r.groups} {r.groups === 1 ? "case" : "cases"}. <a href={`#/?check=${id}`}>List them</a></>
                      : "Ran and found no link."}
                  </dd>
                </dl>
              </div>
            </article>
          );
        })}
      </section>
    </div>
  );
}
