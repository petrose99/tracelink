import { Fragment } from "react";
import { GLOSSARY } from "../checks";
import sweep from "../../../results/sweep-after-fixes.json";
import measured from "../../../results/agent-measure.json";
import blind from "../../../results/blind.json";
import blindPick from "../../../results/blind-usualpick.json";
import blind2 from "../../../results/blind-2.json";
import blind2Old from "../../../results/blind-2-run1-checks.json";
import blindPick2 from "../../../results/blind-2-usualpick.json";
import expl from "../../../results/explanations-summary.json";

const n = (x: number) => x.toLocaleString("en-GB");
const ms = (s: number) => `${n(Math.round(s * 1000))} ms`;

export function AboutPage() {
  return (
    <div className="stack">
      <div className="page-head">
        <h1>About Tracelink</h1>
        <p className="lede">
          Tracelink points a tax officer at links between firms that their returns do not declare, with the records behind each one. It reads one graph of who owns, directs, pays, invoices and
          imports for whom, runs nine relationship checks on it, and gives a tax officer a short list of questions worth asking.
        </p>
        <p>
          <strong>Blind test:</strong> {n(blind2.summary.caught)} of {n(blind2.summary.schemes)} hidden schemes caught, {n(blind2.summary.lookalikesFlagged)} of{" "}
          {n(blind2.summary.lookalikes)} lawful lookalikes questioned (current checks; before the fixes {n(blind.summary.caught)} and{" "}
          {n(blind.summary.lookalikesFlagged)}). The schemes were planted by an AI session that never saw the checks;{" "}
          <a href="#blind-h" onClick={(e) => { e.preventDefault(); document.getElementById("blind-h")?.scrollIntoView(); }}>every miss explained below</a>.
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
          A tax office has more cases than officers. It needs to know which few to ask about first, and it needs records it can show the firm.
        </p>
      </section>

      <section className="card stack-sm" aria-labelledby="who-h">
        <h2 id="who-h">Who it is for</h2>
        <p>
          A tax officer with too many cases. Tracelink gives that officer a worklist ordered by the money behind each pattern, and for each case
          the records behind each question. The officer decides what happens next. No check and no score closes a case or assesses tax.
        </p>
      </section>

      <Morning />

      <Blind />
      <BlindUsualPick />

      <Payoff />

      <UsualPick />

      <AgentMeasure />
      <Explanations />

      <Limits />

      <section className="card stack-sm" aria-labelledby="system-h">
        <h2 id="system-h">The bigger system: the office finds cases, Relate is where each one is worked</h2>
        <ol className="system-flow" aria-label="From the office store to the officer's decision">
          <li className="panel stack-sm">
            <h3>Office store</h3>
            <p className="small">
              A graph server holds every record the office has, for the whole economy. The nine checks run there and build the worklist. Here it is
              Neo4j Community when it runs; without it, the demo file plays the office store.
              The status line at the top of each page says which one built the worklist.
            </p>
          </li>
          <li className="panel stack-sm">
            <h3>Relate: the casework</h3>
            <p className="small">
              Each case gets its own Relate file: when a case opens, its firm and everything two steps out are copied from the office store into
              <span className="mono"> cases/&lt;ref&gt;.rl</span>, and the nine checks on the copy must find the same. When the case closes, the
              copy is sealed with a fingerprint. On the no-install demo the copy is a Relate graph in your browser. The agent may suggest
              links there, as guesses, never records; Tracelink reruns the nine checks as if each were true and shows what would change.
              The officer opens the records, accepts or rejects each guess with a reason, and a rejected guess cannot be suggested again.
            </p>
            <p className="small">
              A sealed case keeps every record it rested on. When the office store receives an amendment to one of them (an amended return,
              a reversed invoice, a corrected director record, a moved bank account), Tracelink runs the case&rsquo;s checks again on a
              throwaway copy with the change applied. The worklist then marks the case &ldquo;Still holds&rdquo; or &ldquo;No longer holds&rdquo;
              with the reason; the sealed file never changes.
            </p>
          </li>
          <li className="panel stack-sm">
            <h3>The officer decides</h3>
            <p className="small">
              The agent drafts; every line cites its records and is checked against them. The officer opens the records and decides whether to
              send an information request. A flag is a question, not a finding.
            </p>
          </li>
        </ol>
      </section>

      <section className="card stack-sm" aria-labelledby="how-h">
        <h2 id="how-h">How it works</h2>
        <div className="grid-3">
          <div className="panel stack-sm">
            <h3>One Relate file</h3>
            <p className="small">
              The casework reads a single Relate store, <span className="mono">data/demo.rl</span>. The server opens it read-only, so nothing
              in the app can change the evidence. You can open the same file with the <span className="mono">relate</span> command line or from Python.
            </p>
            <p className="small">
              The file also holds Tracelink's model, stored with Relate's ontology feature. Relate then refuses a record without its key, a
              value of the wrong type or a link with the wrong ends, and every case file gets the same rules. Relate in the browser cannot
              load the model, so this demo leaves those rules to the case files of the installed app.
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

/** An officer's morning: the five clicks from worklist to a request the officer can defend. */
function Morning() {
  return (
    <section className="card stack-sm" aria-labelledby="morning-h">
      <h2 id="morning-h">An officer's morning</h2>
      <p>Five steps. Try them on the demo.</p>
      <ol className="morning">
        <li>
          <strong>Open the <a href="#/">worklist</a>.</strong> Cases are ordered by the money behind each pattern, and the top few are
          marked to ask this month. Start at the top.
        </li>
        <li>
          <strong>Open the case at the top, <a href="#/case/NV-T-061">NV-T-061</a>.</strong> The case says which check fired, why the
          firms are linked, one line per link with the record behind it, and what to ask. For two firms under one director, try{" "}
          <a href="#/case/NV-T-047">NV-T-047</a>.
        </li>
        <li>
          <strong>Press "Brief me".</strong> An agent reads the same graph and drafts a short brief. Every claim cites a record you can open;
          lawful explanations the firm may give have their own part.
        </li>
        <li>
          <strong>Check the records yourself.</strong> "Show the Cypher" gives the exact query behind a flag. Run it in the{" "}
          <a href="#/graph">graph</a> and walk the links from firm to payment to director.
        </li>
        <li>
          <strong>Decide.</strong> Send one information request to the member with the most money on the pattern, or set the case aside.
        </li>
      </ol>
    </section>
  );
}

/** The blind test (docs/BLIND-TEST.md), both runs side by side. Numbers from results/blind.json (run 1), results/blind-2.json (run 2)
 * and results/blind-2-run1-checks.json (the run-1 checks on run 2's plants). */
function Blind() {
  const s1 = blind.summary;
  const s2 = blind2.summary;
  const so = blind2Old.summary;
  const p1 = blind.predicted;
  const p2 = blind2.predicted;
  const fams = Object.entries(s2.families) as [keyof typeof blind.summary.families, (typeof s2.families)["F1"]][];
  const turnover = blindPick2.summary.methods.turnover;
  const range = (r: number[], a: number, b: number) => `${r[a]}–${r[b]}`;
  const so2 = blind2Old.summary.families;
  const pf = (f: keyof typeof p1, a: number, b: number) => ` (${range(p2[f], a, b)})`;
  const rows: { label: string; r1: string; r2: string; old: string; p1: string; p2: string }[] = [
    { label: "Schemes caught", r1: `${s1.caught} of ${s1.schemes}`, r2: `${s2.caught} of ${s2.schemes}`, old: `${so.caught} of ${so.schemes} (${range(p2.run1Checks, 0, 1)})`, p1: range(p1.all, 0, 1), p2: `${range(p2.all, 0, 1)}; ${s2.touched} more with one firm questioned` },
    { label: "Lawful lookalikes questioned", r1: `${s1.lookalikesFlagged} of ${s1.lookalikes}`, r2: `${s2.lookalikesFlagged} of ${s2.lookalikes}`, old: `${so.lookalikesFlagged} of ${so.lookalikes} (${range(p2.run1Checks, 2, 3)})`, p1: range(p1.all, 2, 3), p2: range(p2.all, 2, 3) },
    { label: "Ordinary firms questioned", r1: n(s1.ordinaryFlags), r2: n(s2.ordinaryFlags), old: n(so.ordinaryFlags), p1: range(p1.ordinary, 0, 1), p2: range(p2.ordinary, 0, 1) },
    { label: "The demo's own nine cases, in each economy", r1: `${s1.demoCaught} of ${s1.demoOf}`, r2: `${s2.demoCaught} of ${s2.demoOf}`, old: `${so.demoCaught} of ${so.demoOf}`, p1: "all", p2: "all" },
  ];
  return (
    <section className="card stack-sm" aria-labelledby="blind-h">
      <h2 id="blind-h">The blind test: what the checks find when someone else plants the schemes</h2>
      <p>
        The demo's nine cases were planted by the people who wrote the checks, so finding them is only a self-test. For evidence, a separate AI
        session that never saw the checks was given the world generator and ten arrangements a tax officer meets, each with a lawful lookalike,
        in plain words. It planted each twice as a scheme and twice as a lookalike in {n(blind.seeds.length)} new economies of{" "}
        {n(blind.firms)} firms. The rules and our predictions were committed first, the answer key was sealed, and the nine checks ran
        unchanged.
      </p>
      <p>
        Run 1 showed where the checks do not look. We changed seven checks using only those explanations, committed the changes and new
        predictions, and a new planter session, which never saw run 1's plants or misses, planted the same ten arrangements in{" "}
        {n(blind2.seeds.length)} fresh economies. Run 2 is reported as it came out, including where it is worse.
      </p>
      <div className="table-wrap usual-pick" tabIndex={0} role="region" aria-label="Blind run 1 and blind run 2 side by side">
        <table>
          <caption className="sr-only">Blind run 1 (before fixes) and blind run 2 (fresh plants, after fixes), with our predictions in brackets, and the run-1 checks on run 2's plants</caption>
          <thead>
            <tr>
              <th scope="col"></th>
              <th scope="col" className="num">Blind run 1 <span className="th-sub">before fixes</span></th>
              <th scope="col" className="num">Blind run 2 <span className="th-sub">fresh plants, after fixes</span></th>
              <th scope="col" className="num">Run-1 checks <span className="th-sub">on run 2's plants</span></th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.label}>
                <th scope="row">{r.label}</th>
                <td className="num num-wrap"><span className="range">{r.r1}</span> <span className="muted range-wrap">({r.p1})</span></td>
                <td className="num num-wrap"><strong className="range">{r.r2}</strong> <span className="muted range-wrap">({r.p2})</span></td>
                <td className="num num-wrap">{r.old}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="small muted">In brackets: what we predicted before the run. The last column is the old checks on the new plants, so the change in the checks is measured on the same plants.</p>
      <p>
        <strong>Where run 2 came out outside the prediction.</strong> Worse: shared premises or bank account caught 3 of 10 (predicted 5–10);
        declared foreign owners questioned 3 of 10 (predicted 0–2); the demo's own cases {s2.demoCaught} of {s2.demoOf} (predicted all).
        Better: successor firms caught 10 of 10 (predicted 4–9); lookalikes questioned {s2.lookalikesFlagged} of 100 (predicted 5–35).
        The drop in shared premises comes from the new plants (the old checks also catch {so2.F4.caught} of them); the drop in importers
        moving together comes partly from the fix (the old checks catch {so2.F9.caught}).
      </p>
      <div className="table-wrap usual-pick" tabIndex={0} role="region" aria-label="Blind test by kind of arrangement">
        <table>
          <caption className="sr-only">Blind test by kind of arrangement, out of 10 each: schemes caught in run 1 and run 2, lawful lookalikes questioned in run 2, and schemes reached in run 2 by picking the firms with the largest turnover</caption>
          <thead>
            <tr>
              <th scope="col">Arrangement</th>
              <th scope="col" className="usual-how">Why run 2 missed what it missed</th>
              <th scope="col" className="num">Run 1<span className="of-n-head"> of 10</span></th>
              <th scope="col" className="num">Run 2<span className="of-n-head"> of 10</span></th>
              <th scope="col" className="num">Look&shy;alikes<span className="of-n-head"> of 10</span></th>
              <th scope="col" className="num">Turnover pick<span className="of-n-head"> of 10</span></th>
            </tr>
          </thead>
          <tbody>
            {fams.map(([f, x]) => [
              <tr key={f} className="fam-row">
                <th scope="row">{x.name}</th>
                <td className="usual-how">{blind2.explained[f]}</td>
                <td className="num">{s1.families[f].caught}<span className="of-n"> of {s1.families[f].schemes}</span></td>
                <td className="num num-wrap"><strong>{x.caught}</strong><span className="of-n"> of {x.schemes}</span> <span className="muted range">{pf(f, 0, 1)}</span></td>
                <td className="num num-wrap">{x.lookalikesFlagged}<span className="of-n"> of {x.lookalikes}</span> <span className="muted range">{pf(f, 2, 3)}</span></td>
                <td className="num">{turnover.families[f].schemes}<span className="of-n"> of {x.schemes}</span></td>
              </tr>,
              <tr key={`${f}-why`} className="why-row">
                <td colSpan={6}>{blind2.explained[f]}</td>
              </tr>,
            ])}
          </tbody>
        </table>
      </div>
      <p className="small muted">"Lookalikes" and "Turnover pick" are run 2; in brackets, run 2's prediction. Turnover pick: how many of the same schemes an audit of the largest firms by turnover would reach (next section).</p>
      <ul className="small blind-notes">
        <li><strong>Lookalikes:</strong> {blind2.explained.lookalikes}</li>
        <li><strong>The demo's cases:</strong> {blind2.explained.demo}</li>
        <li><strong>Ordinary firms:</strong> {blind2.explained.ordinary}</li>
      </ul>
      <details className="small">
        <summary>Why blind run 1 missed what it missed (before the fixes)</summary>
        <ul className="blind-notes">
          {(Object.keys(s1.families) as (keyof typeof blind.explained)[]).map((f) => (
            <li key={f}><strong>{s1.families[f].name}:</strong> {blind.explained[f]}</li>
          ))}
        </ul>
      </details>
      <p className="small muted">
        Where a check looks, it found most arrangements even when someone else built them; where an arrangement takes a shape no check looks at, it
        is missed, so no flag is not a clean bill. The checks are not tuned on run 2's plants; any change will be a third blind run with new
        plants. Rules and predictions: <span className="mono">docs/BLIND-TEST.md</span>; results:{" "}
        <span className="mono">results/blind.json</span>, <span className="mono">results/blind-2.json</span>.
      </p>
    </section>
  );
}

/** The usual audit pick run on the same blind plants, both runs. Numbers from results/blind-usualpick.json and
 * results/blind-2-usualpick.json (python -m world.blind.usualpick). */
function BlindUsualPick() {
  const u1 = blindPick.summary;
  const u2 = blindPick2.summary;
  const keys = [
    { k: "turnover", label: "Largest turnover", how: "the firms with the most money received into their own accounts" },
    { k: "claims", label: "Largest refund or input-credit claims", how: "the firms with the most purchases: money paid out plus the customs value of imports" },
    { k: "sector", label: "Sector rotation", how: "this year's sector, drawn by lot; firms drawn at random within it" },
    { k: "random", label: "Random draw", how: "firms drawn at random from the whole register" },
  ] as const;
  const tf = u2.methods.turnover.families;
  return (
    <section className="card stack-sm" aria-labelledby="blind-pick-h">
      <h2 id="blind-pick-h">The usual audit pick on the same blind plants</h2>
      <p>
        Four common ways of choosing firms for audit, each looking at one firm's own records, picked as many firms as the checks question in each
        blind economy ({n(u1.picked)} in run 1, {n(u2.picked)} in run 2). A scheme counts as reached if the pick holds any one of its firms.
        That is looser than the checks' own "caught", so the checks are shown both ways.
      </p>
      <div className="table-wrap usual-pick" tabIndex={0} role="region" aria-label="Blind schemes reached by each way of picking">
        <table>
          <caption className="sr-only">Blind schemes reached and lawful lookalikes picked by each way of picking, out of 100 each, in blind run 1 and blind run 2</caption>
          <thead>
            <tr>
              <th scope="col">Way of picking</th>
              <th scope="col" className="usual-how">How the firms are chosen</th>
              <th scope="col" className="num">Run 1 <span className="th-sub">schemes · lookalikes</span></th>
              <th scope="col" className="num">Run 2 <span className="th-sub">schemes · lookalikes</span></th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <th scope="row">Tracelink's nine checks<span className="usual-how-inline">firms linked by records they did not declare</span></th>
              <td className="usual-how">firms linked by records they did not declare</td>
              <td className="num num-wrap">{n(u1.checksCaught.schemes)} caught ({n(u1.checksAnyFirm.schemes)} any firm) · {n(u1.checksCaught.lookalikes)}</td>
              <td className="num num-wrap"><strong>{n(u2.checksCaught.schemes)} caught</strong> ({n(u2.checksAnyFirm.schemes)} any firm) · {n(u2.checksCaught.lookalikes)}</td>
            </tr>
            {keys.map((r) => (
              <tr key={r.k}>
                <th scope="row">{r.label}<span className="usual-how-inline">{r.how}</span></th>
                <td className="usual-how">{r.how}</td>
                <td className="num">{n(u1.methods[r.k].schemes)} · {n(u1.methods[r.k].lookalikes)}</td>
                <td className="num">{n(u2.methods[r.k].schemes)} · {n(u2.methods[r.k].lookalikes)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="small muted">
        In run 1 the largest-turnover pick reached {n(u1.methods.turnover.schemes)} schemes, for a reason in the test, not in a tax office: the
        planted firms carried the scheme's money on top of ordinary trade ({u1.medianMoneyInRatio} times a typical firm's money received;{" "}
        {n(u1.plantFirmsPicked.turnover)} of its {n(u1.picked)} picks were planted firms). Run 2's planter was told not to let planted firms stand
        out by extra trade: the ratio fell to {u2.medianMoneyInRatio}, turnover's planted picks to {n(u2.plantFirmsPicked.turnover)}, and the
        schemes it reaches to {n(u2.methods.turnover.schemes)}. It still reaches some of what the checks miss (money going round {tf.F5.schemes} of 10,
        through a firm and out again {tf.F6.schemes} of 10), and picks lawful lookalikes about as often as schemes; an audit of one firm's own books
        does not show the link it left off its return. Results: <span className="mono">results/blind-usualpick.json</span>,{" "}
        <span className="mono">results/blind-2-usualpick.json</span>.
      </p>
    </section>
  );
}

/** The same nine checks on many bigger made-up economies: what they catch and what they leave alone. Numbers from results/sweep-after-fixes.json (the checks in use). */
function Payoff() {
  const s = sweep.summary;
  const firmsPerWorld = sweep.config.firms;
  return (
    <section className="card stack-sm" aria-labelledby="payoff-h">
      <h2 id="payoff-h">Self-test at size: does it run in a bigger economy?</h2>
      <p>
        A self-test, not evidence: the same authors wrote these plants and the checks. The demo has {n(75)} firms. To test the checks at size, the same script wrote {n(s.worlds)} economies of {n(firmsPerWorld)} firms each,
        with different seeds. Each hides the same nine patterns among ordinary trade: seasonal sales, misspelt names, directors who share a
        name, declared groups and foreign owners, firms at shared addresses, firms gone quiet. Each also holds nine lookalikes: firms that
        look linked but are lawful.
      </p>
      <div className="card strip" role="list" aria-label="Results over all economies">
        <div className="metric" role="listitem">
          <span className="metric-value">{n(s.firmsScanned)}</span>
          <span className="metric-label">firms scanned in {n(s.worlds)} economies</span>
        </div>
        <div className="metric" role="listitem">
          <span className="metric-value">{n(s.caught)} of {n(s.planted)}</span>
          <span className="metric-label">self-planted patterns raised as cases (self-test)</span>
        </div>
        <div className="metric" role="listitem">
          <span className="metric-value">{n(s.lookalikesFlagged + s.otherFlags)}</span>
          <span className="metric-label">lookalikes or ordinary firms flagged{s.otherFlags ? ` (${n(s.otherFlags)} ordinary: two different people whose names are one letter apart)` : ""}</span>
        </div>
        <div className="metric" role="listitem">
          <span className="metric-value">{ms(s.checksS.median)}</span>
          <span className="metric-label">nine checks on Relate, per economy</span>
        </div>
      </div>
      <p>
        In each economy about {n(Math.round(s.firmsFlagged / s.worlds))} of {n(firmsPerWorld)} firms reach the worklist, and every case
        cites its records: {n(s.proofRecords)} in all. Each economy is about {n(Math.round(s.nodes.median))} nodes and{" "}
        {n(Math.round(s.links.median))} links; it loads into Relate in {Math.round(s.loadS.median)} s and the nine checks then take{" "}
        {ms(s.checksS.median)} (median, on a {sweep.env.cores}-core server running {sweep.config.workers} economies at once).
      </p>
      <p className="small muted">
        What this shows: the checks run at this size and find what they were written for, and among {n(s.firmsScanned)} ordinary and lawful firms they question {s.otherFlags ? `only ${n(s.otherFlags)}` : "none"}. It is not a
        measured accuracy on real data; the background economy is made up. One known gap remains: two ordinary customers of one supplier who
        use one customs agent at its list price are flagged, unless a third importer pays the same price (see below). These are the checks
        as changed after blind run 1. Run it yourself: <span className="mono">python -m world.sweep --seeds 1-3</span>.
      </p>
    </section>
  );
}


/** The usual ways of picking firms for audit, without linked records, given as many firms as the worklist. From results/sweep-after-fixes.json. */
function UsualPick() {
  const s = sweep.summary;
  const perWorld = Math.round(s.firmsFlagged / s.worlds);
  const rows: { label: string; how: string; reached: number }[] = [
    { label: "Largest turnover", how: "the firms with the most money received into their own accounts", reached: s.usualPick.turnover.reached },
    { label: "Largest refund or input-credit claims", how: "the firms with the most purchases: money paid out plus the customs value of imports", reached: s.usualPick.claims.reached },
    { label: "Sector rotation", how: "this year's sector, drawn by lot; firms drawn at random within it", reached: s.usualPick.sector.reached },
    { label: "Random draw", how: "firms drawn at random from the whole register", reached: s.usualPick.random.reached },
  ];
  return (
    <section className="card stack-sm" aria-labelledby="usual-h">
      <h2 id="usual-h">Compared with the usual audit pick</h2>
      <p>
        On the self-test economies above: would a tax office have found these firms without joining the records? In each of the {n(s.worlds)} economies, four common ways of
        choosing firms for audit each picked {n(perWorld)} firms, as many as the worklist holds. Each looks at one firm's own records only. A
        hidden pattern counts as reached if the pick includes any one of its firms, which is generous: auditing one firm on its own books does
        not show a link it left off its return.
      </p>
      <div className="table-wrap usual-pick" tabIndex={0} role="region" aria-label="Hidden patterns reached by each way of picking">
        <table>
          <caption className="sr-only">Hidden patterns reached by each way of picking {n(perWorld)} firms per economy</caption>
          <thead>
            <tr>
              <th scope="col">Way of picking</th>
              <th scope="col" className="usual-how">How the firms are chosen</th>
              <th scope="col" className="num">Hidden patterns reached</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <th scope="row">Tracelink's nine checks<span className="usual-how-inline">firms linked by records they did not declare</span></th>
              <td className="usual-how">firms linked by records they did not declare</td>
              <td className="num"><strong>all (self-test)</strong></td>
            </tr>
            {rows.map((r) => (
              <tr key={r.label}>
                <th scope="row">{r.label}<span className="usual-how-inline">{r.how}</span></th>
                <td className="usual-how">{r.how}</td>
                <td className="num">{n(r.reached)} of {n(s.planted)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="small muted">
        The four picks were written down before the run (README, "Would the usual audit pick have found them?"). In these economies none of the firms
        behind the hidden patterns is among the largest by money received or by purchases, and a draw reaches about what chance gives.
      </p>
    </section>
  );
}

/** One measured run of the live case agent on the demo world. Numbers from results/agent-measure.json (python -m agent.measure). */
function AgentMeasure() {
  const s = measured.summary;
  const d = s.dropped;
  const removed = d.unknownRecord + d.noRecord + d.wrongFact;
  const quiet = s.lookalike.answered + s.ordinary.answered;
  const runs = measured.earlierRuns.filter((r) => r.run < measured.run).map((r) => r.casesQuestioned.split(" ")[0]).concat([String(s.case.raisedQuestion)]);
  const wrong = measured.earlierRuns.filter((r) => r.run < measured.run).map((r) => r.wronglyQuestioned.split(" ")[0]).concat([String(s.wronglyQuestioned)]);
  const date = new Date(measured.date + "T12:00:00Z").toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });
  const models = Object.entries(s.modelAnswered).map(([m, k]) => `${m} (${n(k as number)} brief${k === 1 ? "" : "s"})`).join(" and ");
  const rows = [
    { label: "Planted cases", what: "firms behind the nine hidden patterns", g: s.case, good: "a question is right" },
    { label: "Lookalikes", what: "the same pattern, but declared or within lawful bounds", g: s.lookalike, good: "a question is wrong" },
    { label: "Ordinary firms", what: "no check flags them", g: s.ordinary, good: "a question is wrong" },
  ];
  return (
    <section className="card stack-sm" aria-labelledby="measure-h">
      <h2 id="measure-h">How the case agent did</h2>
      <p>
        The checks are measured above; the agent that drafts the brief is measured here. On {date} it briefed {n(s.answered)} firms of the
        demo, one brief each: the {n(s.case.answered)} planted cases (firms behind the hidden patterns), their {n(s.lookalike.answered)} lookalikes and {n(s.ordinary.answered)}{" "}
        ordinary firms. Every line it wrote went through the same record and fact check as on the case page.
      </p>
      <div className="card strip" role="list" aria-label="The agent's claims">
        <div className="metric" role="listitem">
          <span className="metric-value">{n(s.claims)}</span>
          <span className="metric-label">claims written</span>
        </div>
        <div className="metric" role="listitem">
          <span className="metric-value">{n(s.kept)}</span>
          <span className="metric-label">kept: every record exists and every fact matches</span>
        </div>
        <div className="metric" role="listitem">
          <span className="metric-value">{n(removed)}</span>
          <span className="metric-label">
            removed before the officer saw them: {n(d.unknownRecord)} cited a record that is not there, {n(d.wrongFact)} had a wrong fact
            {d.noRecord ? `, ${n(d.noRecord)} cited nothing` : ""}
          </span>
        </div>
      </div>
      <div className="table-wrap usual-pick" tabIndex={0} role="region" aria-label="Which firms the agent put a question to">
        <table>
          <caption className="sr-only">Firms the agent said had something to explain, by kind of firm</caption>
          <thead>
            <tr>
              <th scope="col">Firms briefed</th>
              <th scope="col" className="usual-how">What they are</th>
              <th scope="col" className="num">Agent raises a question</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.label}>
                <th scope="row">{r.label}<span className="usual-how-inline">{r.what}</span></th>
                <td className="usual-how">{r.what}</td>
                <td className="num">{n(r.g.raisedQuestion)} of {n(r.g.answered)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p>
        {s.wronglyQuestioned === 0
          ? `It put no question to any of the ${n(quiet)} lookalike or ordinary firms. `
          : `It put a question to ${n(s.wronglyQuestioned)} of the ${n(quiet)} lookalike or ordinary firms. `}
        {s.case.raisedQuestion < s.case.answered &&
          "The planted case it let pass is two firms at one address that pay each other: the brief lists the shared address and every payment, with their records, and then calls it ordinary trade. "}
        The officer reads the records either way; that is why a brief is a draft.
      </p>
      <p className="small muted">
        These are run {n(measured.run)}'s {n(s.firms)} briefs, checked again after five fixes to the checker (each fix restored a line the agent had
        right). The configured model, Gemma 4 31B, was busy every time, so {models} answered. A small sample: one made-up world, built the
        same way each time. A language model does not answer the same way twice: in runs 1 to {n(measured.run)} it questioned {runs.join(", ")} of
        the 9 planted cases, and wrongly questioned {wrong.join(", ")} lookalike or ordinary firms. Run it with your own key:{" "}
        <span className="mono">python -m agent.measure</span> (README, "How the case agent did").
      </p>
    </section>
  );
}

/** Several explanations per case, measured (python -m world.blind.explanations; results/explanations-summary.json). */
function Explanations() {
  type T = typeof expl.blind1.summary.scheme;
  const rows: { label: string; t: T }[] = [
    { label: "Blind run 1: schemes", t: expl.blind1.summary.scheme },
    { label: "Blind run 1: lawful lookalikes", t: expl.blind1.summary.lookalike },
    { label: "Blind run 2: schemes", t: expl.blind2.summary.scheme },
    { label: "Blind run 2: lawful lookalikes", t: expl.blind2.summary.lookalike },
    { label: "Demo: planted cases", t: expl.demo.summary.scheme },
    { label: "Demo: lookalikes", t: expl.demo.summary.lookalike },
  ];
  const all = rows.map((r) => r.t);
  const copies = all.reduce((a, t) => a + t.copies, 0), firms = all.reduce((a, t) => a + t.firms, 0);
  const l1 = expl.blind1.summary.lookalike, l2 = expl.blind2.summary.lookalike, s1 = expl.blind1.summary.scheme, s2 = expl.blind2.summary.scheme;
  return (
    <section className="card stack-sm" aria-labelledby="expl-about-h">
      <h2 id="expl-about-h">Several explanations, side by side: do the records settle it?</h2>
      <p>
        On a case page, "What the records say about each explanation" names three to five lawful and unlawful explanations of what the
        records show (one owner behind both firms; a loan; ordinary purchases at the supplier's price) and tests each on its own
        throwaway Relate copy of the case's records: the records for it, the records against it, what no record shows, and what the nine
        checks would find if its guess were true. It names no winner and gives no score. We ran it on {n(firms)} firms: the first firm of
        every blind plant (schemes and lawful lookalikes, both runs) and the demo's planted cases and lookalikes, {n(copies)} throwaway copies in all.
      </p>
      <div className="table-wrap usual-pick" tabIndex={0} role="region" aria-label="How often the records hold up each side">
        <table>
          <caption className="sr-only">For each group of firms, how often an unlawful or a lawful explanation has records for it and none against it</caption>
          <thead>
            <tr>
              <th scope="col">Firms</th>
              <th scope="col" className="num">An unlawful explanation holds up</th>
              <th scope="col" className="num">A lawful one holds up</th>
              <th scope="col" className="num">Only the unlawful side holds up</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.label}>
                <th scope="row">{r.label}</th>
                <td className="num">{n(r.t.unlawfulStands)} of {n(r.t.firms)}</td>
                <td className="num">{n(r.t.lawfulStands)} of {n(r.t.firms)}</td>
                <td className="num">{n(r.t.onlyUnlawfulStands)} of {n(r.t.firms)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p>
        The records alone rarely settle it. In blind runs 1 and 2, {n(l1.unlawfulStands)} and {n(l2.unlawfulStands)} of 100 lawful lookalikes had an unlawful
        explanation with records for it and none against, and for about as many a lawful one did too. Where only the unlawful side held up,
        that was a scheme {n(s1.onlyUnlawfulStands)} and {n(s2.onlyUnlawfulStands)} times in 100, and a lawful firm {n(l1.onlyUnlawfulStands)} and{" "}
        {n(l2.onlyUnlawfulStands)} times: about twice as often, and still one lawful firm in five. That is why the page shows both sides and
        leaves the weighing to the officer, and why a one-sided table is a reason to ask the firm, not a finding.
      </p>
      <p className="small muted">
        "Holds up" means at least one record line for it and none against; it is used for this count only and never shown on a case page.
        Explanations from the scripted list (every one that applies), as with no model key. Records Tracelink does not hold (loan agreements,
        contracts, invoices between local firms) are listed as missing, so lawful explanations that rest on them can look weaker than they are.
        Run it: <span className="mono">python -m world.blind.explanations</span> (README, "Several explanations, side by side").
      </p>
    </section>
  );
}

/** What a flag cannot tell the officer, with the two worked examples from docs/LIMITS.md (python -m world.limits). */
function Limits() {
  return (
    <section className="card stack-sm" aria-labelledby="limits-h">
      <h2 id="limits-h">What a flag does not tell you</h2>
      <p>
        A flag is a question, not a finding. The numbers above show that the hidden patterns are found and that lawful firms in a background we
        built are left alone. They cannot show accuracy on a real register, and the checks see only links some record holds. Two worked
        examples:
      </p>
      <div className="grid-2">
        <div className="panel stack-sm">
          <h3>A lawful pair the checks would question</h3>
          <p className="small">
            Cobalt Foods and Gale Hardware, two unrelated firms, both buy steel racking from Northgate Metals at its list price through Portside
            Clearing, the agent most importers at the port use. Check R3 flags them: same goods, same supplier, same agent, same price.
          </p>
          <p className="small">
            <strong>What to do:</strong> confirm the supplier's published price and that the agent clears for many importers; if the firms share
            nothing else, close the case with that reason.
          </p>
        </div>
        <div className="panel stack-sm">
          <h3>A hidden pattern the checks miss</h3>
          <p className="small">
            Rosa Lima directs Elm Minerals and Zephyr Pharma, which pay each other 278,722 XTS and declare nothing: R4 flags them. Put her brother
            in as Zephyr Pharma's director and every payment stays the same, but no check fires. No record says they are family.
          </p>
          <p className="small">
            <strong>What to do:</strong> keep tip-offs and the usual sources of cases; on an open case, look at the firm's largest counterparties
            on the graph page.
          </p>
        </div>
      </div>
      <p className="small muted">
        The full text is <span className="mono">docs/LIMITS.md</span>; both examples rebuild with <span className="mono">python -m world.limits</span>.
      </p>
    </section>
  );
}
