import { Fragment } from "react";
import { GLOSSARY } from "../checks";
import sweep from "../../../results/sweep.json";
import measured from "../../../results/agent-measure.json";
import blind from "../../../results/blind.json";
import blindPick from "../../../results/blind-usualpick.json";

const n = (x: number) => x.toLocaleString("en-GB");
const ms = (s: number) => `${n(Math.round(s * 1000))} ms`;

export function AboutPage() {
  return (
    <div className="stack">
      <div className="page-head">
        <h1>About Tracelink</h1>
        <p className="lede">
          Tracelink finds the links firms didn't declare, with the records to prove it. It reads one graph of who owns, directs, pays, invoices and
          imports for whom, runs nine relationship checks on it, and gives a tax officer a short list of questions worth asking.
        </p>
        <p>
          <strong>Blind test:</strong> of {n(blind.summary.schemes)} schemes planted by an AI session that never saw the checks, the checks caught{" "}
          {n(blind.summary.caught)} and questioned {n(blind.summary.lookalikesFlagged)} of {n(blind.summary.lookalikes)} lawful lookalikes;{" "}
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

      <Morning />

      <Blind />
      <BlindUsualPick />

      <Payoff />

      <UsualPick />

      <AgentMeasure />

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
      <p>Five steps, about ten minutes a case. Try them on the demo.</p>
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
          a lawful explanation is listed next to each one.
        </li>
        <li>
          <strong>Check the proof yourself.</strong> "Show the Cypher" gives the exact query behind a finding. Run it in the{" "}
          <a href="#/graph">graph</a> and walk the links from firm to payment to director.
        </li>
        <li>
          <strong>Decide.</strong> Send one information request to the member with the most money on the pattern, or set the case aside.
          The officer decides; no check closes a case or assesses tax.
        </li>
      </ol>
    </section>
  );
}

/** The blind test (docs/BLIND-TEST.md): plants written by a session that never saw the checks. Numbers from results/blind.json. */
function Blind() {
  const s = blind.summary;
  const fams = Object.entries(s.families) as [keyof typeof blind.explained, (typeof s.families)["F1"]][];
  const p = blind.predicted;
  const turnover = blindPick.summary.methods.turnover;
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
      <div className="card strip" role="list" aria-label="Blind test results">
        <div className="metric" role="listitem">
          <span className="metric-value">{n(s.caught)} of {n(s.schemes)}</span>
          <span className="metric-label">schemes caught (we predicted {p.all[0]}–{p.all[1]})</span>
        </div>
        <div className="metric" role="listitem">
          <span className="metric-value">{n(s.lookalikesFlagged)} of {n(s.lookalikes)}</span>
          <span className="metric-label">lawful lookalikes questioned, all one kind</span>
        </div>
        <div className="metric" role="listitem">
          <span className="metric-value">{n(s.ordinaryFlags)}</span>
          <span className="metric-label">ordinary firms questioned</span>
        </div>
        <div className="metric" role="listitem">
          <span className="metric-value">{n(s.missed)} + {n(s.touched)}</span>
          <span className="metric-label">schemes missed, plus {n(s.touched)} where a firm was flagged but not the link; why, below</span>
        </div>
      </div>
      <div className="table-wrap usual-pick" tabIndex={0} role="region" aria-label="Blind test by kind of arrangement">
        <table>
          <caption className="sr-only">Blind test: schemes caught and lawful lookalikes questioned, by kind of arrangement, out of 10 each; "Lookalikes" counts lawful lookalikes questioned; "Turnover pick" counts schemes reached by picking the firms with the largest turnover</caption>
          <thead>
            <tr>
              <th scope="col">Arrangement</th>
              <th scope="col" className="usual-how">What the checks do and do not look at</th>
              <th scope="col" className="num">Caught<span className="of-n-head"> of 10</span></th>
              <th scope="col" className="num">Lookalikes<span className="of-n-head"> of 10</span></th>
              <th scope="col" className="num">Turnover pick<span className="of-n-head"> of 10</span></th>
            </tr>
          </thead>
          <tbody>
            {fams.map(([f, x]) => (
              <tr key={f}>
                <th scope="row">{x.name}<span className="usual-how-inline">{blind.explained[f]}</span></th>
                <td className="usual-how">{blind.explained[f]}</td>
                <td className="num">{x.caught}<span className="of-n"> of {x.schemes}</span></td>
                <td className="num">{x.lookalikesFlagged}<span className="of-n"> of {x.lookalikes}</span></td>
                <td className="num">{turnover.families[f].schemes}<span className="of-n"> of {x.schemes}</span></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="small muted">
        "Turnover pick" is how many of the same schemes an audit of the largest firms by turnover would reach (next section). Where a
        check looks, it finds the arrangement even when someone else built it; where an arrangement takes a shape no check looks at, it
        is missed, so no flag is not a clean bill. The checks are not tuned on these plants; any change will be a second blind run with new
        plants. Rules and predictions: <span className="mono">docs/BLIND-TEST.md</span>; result: <span className="mono">results/blind.json</span>.
      </p>
    </section>
  );
}

/** The usual audit pick run on the same blind plants. Numbers from results/blind-usualpick.json (python -m world.blind.usualpick). */
function BlindUsualPick() {
  const u = blindPick.summary;
  const m = u.methods;
  const tf = m.turnover.families;
  const rows: { label: string; how: string; reached: number; look: number }[] = [
    { label: "Largest turnover", how: "the firms with the most money received into their own accounts", reached: m.turnover.schemes, look: m.turnover.lookalikes },
    { label: "Largest refund or input-credit claims", how: "the firms with the most purchases: money paid out plus the customs value of imports", reached: m.claims.schemes, look: m.claims.lookalikes },
    { label: "Sector rotation", how: "this year's sector, drawn by lot; firms drawn at random within it", reached: m.sector.schemes, look: m.sector.lookalikes },
    { label: "Random draw", how: "firms drawn at random from the whole register", reached: m.random.schemes, look: m.random.lookalikes },
  ];
  return (
    <section className="card stack-sm" aria-labelledby="blind-pick-h">
      <h2 id="blind-pick-h">The usual audit pick on the same blind plants</h2>
      <p>
        Four common ways of choosing firms for audit, each looking at one firm's own records, picked as many firms as the checks question in each
        blind economy ({n(u.picked)} in all). A scheme counts as reached if the pick holds any one of its firms. That is looser than the checks'
        own "caught", so the checks are shown both ways.
      </p>
      <div className="table-wrap usual-pick" tabIndex={0} role="region" aria-label="Blind schemes reached by each way of picking">
        <table>
          <caption className="sr-only">Blind schemes reached and lawful lookalikes picked by each way of picking, out of {n(u.schemes)} each</caption>
          <thead>
            <tr>
              <th scope="col">Way of picking</th>
              <th scope="col" className="usual-how">How the firms are chosen</th>
              <th scope="col" className="num">Schemes reached</th>
              <th scope="col" className="num">Lookalikes picked</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <th scope="row">Tracelink's nine checks<span className="usual-how-inline">firms linked by records they did not declare</span></th>
              <td className="usual-how">firms linked by records they did not declare</td>
              <td className="num num-wrap"><strong>{n(u.checksCaught.schemes)} caught</strong> ({n(u.checksAnyFirm.schemes)} any firm)</td>
              <td className="num">{n(u.checksCaught.lookalikes)}</td>
            </tr>
            {rows.map((r) => (
              <tr key={r.label}>
                <th scope="row">{r.label}<span className="usual-how-inline">{r.how}</span></th>
                <td className="usual-how">{r.how}</td>
                <td className="num">{n(r.reached)} of {n(u.schemes)}</td>
                <td className="num">{n(r.look)} of {n(u.lookalikes)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="small muted">
        Largest turnover reaches far more here than on the self-test, for a reason in the test, not in a tax office: the planted firms carry the
        scheme's money on top of ordinary trade, so they receive {u.medianMoneyInRatio} times as much as a typical firm, and{" "}
        {n(u.plantFirmsPicked.turnover)} of its {n(u.picked)} picks are planted firms. It picks lawful lookalikes as often as schemes, and an audit of
        one firm's own books does not show the link it left off its return. Where it reaches what the checks miss (money going round{" "}
        {tf.F5.schemes} of 10, through a firm and out again {tf.F6.schemes} of 10, split invoices {tf.F10.schemes} of 10), those are the shapes a
        next set of checks should look at. Result: <span className="mono">results/blind-usualpick.json</span>.
      </p>
    </section>
  );
}

/** The same nine checks on many bigger made-up economies: what they catch and what they leave alone. Numbers from results/sweep.json. */
function Payoff() {
  const s = sweep.summary;
  const firmsPerWorld = sweep.config.firms;
  return (
    <section className="card stack-sm" aria-labelledby="payoff-h">
      <h2 id="payoff-h">Self-test at size: does it run in a bigger economy?</h2>
      <p>
        A self-test, not evidence: the same authors wrote these plants and the checks. The demo has {n(68)} firms. To test the checks at size, the same script wrote {n(s.worlds)} economies of {n(firmsPerWorld)} firms each,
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
          <span className="metric-label">lookalikes or ordinary firms flagged</span>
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
        {ms(s.checksS.median)} (median, on a Kaggle machine running four economies at once).
      </p>
      <p className="small muted">
        What this shows: the checks run at this size and find what they were written for and do not misfire on ordinary, lawful records at this size. It is not a
        measured accuracy on real data; the background economy is made up, and one known gap remains (ordinary customers of one supplier who
        all use one customs agent at list price would be flagged). Run it yourself: <span className="mono">python -m world.sweep --seeds 1-3</span>.
      </p>
    </section>
  );
}


/** The usual ways of picking firms for audit, without linked records, given as many firms as the worklist. From results/sweep.json. */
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
