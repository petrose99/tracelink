import { Fragment } from "react";
import { GLOSSARY } from "../checks";

export function AboutPage() {
  return (
    <div className="stack">
      <div className="page-head">
        <h1>About Tracelink</h1>
        <p className="lede">
          Tracelink finds the links firms didn't declare, with the records to prove it. It reads one graph of who owns, directs, pays, invoices and
          imports for whom, runs nine relationship checks on it, and gives a tax officer a short list of questions worth asking.
        </p>
      </div>

      <section className="card stack-sm" aria-labelledby="problem-h">
        <h2 id="problem-h">The problem</h2>
        <p>
          A firm can lower its tax by trading with a related party at a price no stranger would accept: a sister company abroad, a firm run by the
          same director, a supplier at the same address. When the link is not declared, each return looks fine on its own. The link only shows
          when you join the records: the company register, bank payments, customs declarations, invoices and tax returns.
        </p>
        <p>
          A tax office has more cases than officers. It needs to know which few to ask about first, and it needs proof it can show the firm.
        </p>
      </section>

      <section className="card stack-sm" aria-labelledby="who-h">
        <h2 id="who-h">Who it is for</h2>
        <p>
          A tax officer with too many cases. Tracelink gives that officer a worklist ordered by the money behind each pattern, and for each case
          the records that make the claim. The officer decides what happens next. No check and no score closes a case or assesses tax.
        </p>
      </section>

      <section className="card stack-sm" aria-labelledby="how-h">
        <h2 id="how-h">How it works</h2>
        <div className="grid-3">
          <div className="panel stack-sm">
            <h3>One Relate file</h3>
            <p className="small">
              The whole world lives in a single Relate store, <span className="mono">data/demo.rl</span>. The server opens it read-only, so nothing
              in the app can change the evidence. You can open the same file with the <span className="mono">relate</span> command line or from Python.
            </p>
          </div>
          <div className="panel stack-sm">
            <h3>Nine checks in Cypher</h3>
            <p className="small">
              Each check is a readable <span className="mono">.cypher</span> file. A hit names the firms and cites the records behind it: payments,
              declarations, invoices, returns and register entries. See them on the <a href="#/checks">Checks</a> page.
            </p>
          </div>
          <div className="panel stack-sm">
            <h3>One question per group</h3>
            <p className="small">
              Firms a check links become one case. One information request goes to the member with the most money on the pattern; the others are
              not contacted for it.
            </p>
          </div>
        </div>
      </section>

      <section className="card stack-sm" aria-labelledby="data-h">
        <h2 id="data-h">Made-up data</h2>
        <p>
          Every firm, person, address and amount here is invented. The country is Norvale, a made-up place; firms are numbered NV-T-000 and amounts
          are in XTS, the code reserved for testing. A seeded script writes the world, plants nine patterns and a few lookalikes that should stay
          quiet, and the app never reads which ones were planted.
        </p>
      </section>

      <section className="card stack-sm" aria-labelledby="g-h">
        <h2 id="g-h">Glossary</h2>
        <dl className="kv">
          {GLOSSARY.map((g) => (
            <Fragment key={g.term}>
              <dt>{g.term}</dt>
              <dd>{g.def}</dd>
            </Fragment>
          ))}
        </dl>
      </section>
    </div>
  );
}
