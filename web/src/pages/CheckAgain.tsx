import { useEffect, useState } from "react";
import { verifyCase, type VerifyResult } from "../data";
import { isStaticSite } from "../relate/client";

type Run = { state: "idle" } | { state: "running" } | { state: "done"; r: VerifyResult } | { state: "error"; message: string };

/** What the officer's checks found, in words: "common director with Elm Minerals" (the case firm left out). */
function foundWords(r: VerifyResult, firm: string): string {
  const f = r.found ?? [];
  if (!f.length) return "nothing for this case";
  return f.map((h) => {
    const others = h.members.filter((m) => m !== firm).map((m) => r.names?.[m] ?? m);
    const what = h.title ? h.title.charAt(0).toLowerCase() + h.title.slice(1) : h.check;
    return others.length ? `${what}, with ${others.join(" and ")}` : what;
  }).join("; ");
}

/** One verify_case line as the officer reads it: "DIFFERENT  plain export: …" → "plain export: …". */
const plain = (x: string) => x.replace(/^(matches|DIFFERENT) +/, "").replace(/\b([0-9a-f]{12})[0-9a-f]{52}\b/g, "$1…");

function Command({ cmd }: { cmd: string }) {
  return <code className="cmd-line">{cmd}</code>;
}

/** The result of one run, in the four states of showcase-ux.md §4.3. */
function Result({ run, firm, altered }: { run: Run; firm: string; altered: boolean }) {
  if (run.state === "running")
    return <p className="small muted">Checking the seal, both files and the nine checks…</p>;
  if (run.state === "error")
    return <p className="small">The check could not run: {run.message}. In a terminal, <span className="mono">python -m tracelink.verify_case</span> on the case&rsquo;s seal runs it.</p>;
  if (run.state !== "done") return null;
  const r = run.r;
  if (r.error)
    return (<>
      <p className="small">The check could not run: {r.error}. The command below runs it in a terminal.</p>
      <Command cmd={r.command} />
    </>);
  if (r.ok && r.inBrowser)
    return (
      <p className="small verify-same"><span aria-hidden="true">✓ </span><strong>Checked in your browser:</strong> the sealed file is
        as the officer left it. Its plain export matches its fingerprint and the nine checks on it give the officer&rsquo;s
        result: {foundWords(r, firm)}. The Relate file
        itself is checked by the installed app (<span className="mono">python -m tracelink.verify_case</span>).</p>
    );
  if (r.ok)
    return (<>
      <p className="small verify-same"><span aria-hidden="true">✓ </span><strong>Same result as the officer&rsquo;s.</strong> The seal
        matches, the Relate file and its plain export match their fingerprints, and the nine checks (the version the officer ran)
        find the same: {foundWords(r, firm)}.</p>
      <p className="small">Anyone can run the same check without this app:</p>
      <Command cmd={r.command} />
    </>);
  return (<>
    <p className="small"><strong>{altered ? "Not the officer's case file as sealed:" : "Not the same result as the officer's:"}</strong></p>
    <ul className="small verify-problems">{r.problems.map((p, i) => <li key={i}>{plain(p)}</li>)}</ul>
    {!r.inBrowser && <Command cmd={r.command} />}
  </>);
}

/** "Check this case again" in the closed line (sh1 part 5): runs verify_case on the server; "See a check fail" checks the
 * shipped altered copy. On the static site (sh1 part 9) a case the build sealed is checked in the browser, and "See a
 * check fail" is left out (it needs the server's altered case file). */
export function CheckAgain({ firm, review }: { firm: string; review?: number }) {
  const [run, setRun] = useState<Run>({ state: "idle" });
  const [bad, setBad] = useState<Run>({ state: "idle" });
  useEffect(() => { setRun({ state: "idle" }); setBad({ state: "idle" }); }, [firm]);
  const go = async (altered: boolean) => {
    const set = altered ? setBad : setRun;
    set({ state: "running" });
    const r = await verifyCase(firm, altered, review);
    set(r.ok ? { state: "done", r: r.data } : { state: "error", message: r.message });
  };
  return (
    <div className="stack-sm check-again">
      <p className="small">Make sure the sealed file has not changed since it was closed and still gives the officer&rsquo;s result.</p>
      <div className="row">
        <button type="button" className="btn" onClick={() => go(false)} disabled={run.state === "running"}
          aria-describedby={`check-again-out${review ? `-${review}` : ""}`}>{run.state === "running" ? "Checking…" : review ? "Check this review again" : "Check this case again"}</button>
      </div>
      <div id={`check-again-out${review ? `-${review}` : ""}`} className="stack-sm" aria-live="polite"><Result run={run} firm={firm} altered={false} /></div>
      {!isStaticSite && !review && <details className="see-fail">
        <summary className="small">See a check fail</summary>
        <div className="stack-sm" style={{ marginTop: 6 }}>
          <p className="small">A copy of a sealed demo case with one register row taken out.</p>
          <div className="row">
            <button type="button" className="btn" onClick={() => go(true)} disabled={bad.state === "running"}>
              {bad.state === "running" ? "Checking…" : "Check the altered copy"}</button>
          </div>
          <div className="stack-sm" aria-live="polite"><Result run={bad} firm="NV-T-047" altered /></div>
        </div>
      </details>}
    </div>
  );
}
