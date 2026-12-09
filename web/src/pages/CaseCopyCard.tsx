import { useEffect, useState } from "react";
import { useCaseClosed } from "../caseClosed";
import { CASE_CLOSED, OFFICE_CHANGED, caseCopy, officeSince, pullSince, type CaseCopy, type OfficeSince } from "../data";
import { usePart } from "../parts";

/** The case's own Relate file: copied out of the office store when the case opens, sealed when it closes. */
export function CaseCopyCard({ firm, names = {} }: { firm: string; names?: Partial<Record<string, string>> }) {
  const [c, setC] = useState<CaseCopy | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [pullErr, setPullErr] = useState<string | null>(null);
  const [since, setSince] = useState<OfficeSince | null>(null);
  const [pulling, setPulling] = useState(false);
  const [pulled, setPulled] = useState<string | null>(null);
  const pc = usePart();

  useEffect(() => {
    let live = true;
    setC(null);
    setErr(null);
    setSince(null);
    setPulled(null);
    caseCopy(firm, "open").then((r) => {
      if (!live) return;
      if (r.ok) { setC(r.data); officeSince(firm).then((s) => { if (live) setSince(s); }); }
      else setErr(r.message);
    });
    // Brief me looks too, before every brief: when it finds something new, look again here.
    const again = (e: Event) => { if ((e as CustomEvent).detail === firm) officeSince(firm).then((s) => { if (live) setSince(s); }); };
    window.addEventListener(OFFICE_CHANGED, again);
    // Closed on the page (4zv): the copy is sealed now; show its seal.
    const closed = (e: Event) => { if ((e as CustomEvent).detail === firm) caseCopy(firm, "status").then((r) => { if (live && r.ok) setC(r.data); }); };
    window.addEventListener(CASE_CLOSED, closed);
    return () => { live = false; window.removeEventListener(OFFICE_CHANGED, again); window.removeEventListener(CASE_CLOSED, closed); };
  }, [firm]);
  // On the static site a case closed earlier in this browser is sealed again after a reload (caseClosed.ts).
  const ctx = useCaseClosed();
  useEffect(() => { if (ctx?.firm === firm && ctx.copy?.state === "sealed") setC(ctx.copy); }, [ctx, firm]);

  const pullIn = async () => {
    setPulling(true); setPullErr(null); setPulled(null);
    const r = await pullSince(firm);
    setPulling(false);
    if (!r.ok) { setPullErr(r.message); return; }
    setC(r.data.copy);
    pc?.reload();       // pd1 §6: a judgment resting on a changed record now needs a new look
    const n = r.data.pulled.length + r.data.updated.length;
    const nA = r.data.amended?.length ?? 0;
    const what = [nA ? (nA === 1 ? "one amendment" : `${nA} amendments`) : "", n ? (n === 1 ? "one record" : `${n.toLocaleString("en-GB")} records`) : ""].filter(Boolean).join(" and ");
    const checks = nA && r.data.line ? ` The nine checks on the copy, with ${nA === 1 ? "this change" : "these changes"}: ${r.data.line}.` : "";
    setPulled(`${what ? what[0].toUpperCase() + what.slice(1) + " p" : "P"}ulled in and marked as pulled.${checks}`);
    setSince(await officeSince(firm));
  };
  const amds = since?.amendments ?? [];
  const nRec = (since?.new.length ?? 0) + (since?.changed.length ?? 0);
  const day = (iso: string) => new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });

  // sh1 part 9: a case the static site's build closed and sealed; its plain export and seal are shipped with the site.
  const shipped = !!c?.shipped;
  const where = c?.inBrowser || shipped ? "" : <>, <span className="mono">{c?.file?.split("/").slice(-2).join("/")}</span></>;
  const nFirms = c?.firms?.length ?? 0;
  // The file's own folder and name only (cases/NV-T-061.rl), never the machine's full path.
  const short = c?.file ? c.file.split("/").slice(-2).join("/") : "";
  const place = c?.inBrowser ? "a Relate graph in your browser" : short;
  const match = c?.check ? (c.check.same ? "checks match" : "checks differ") : "";
  return (
    <section className="card copy-row" aria-labelledby="copy-h" aria-busy={!c && !err}>
      <h2 id="copy-h" className="sr-only">Case copy in Relate</h2>
      {err && <p className="small" role="alert">The case copy could not be made: {err}</p>}
      {!c && !err && <p className="small muted" role="status">Copying this case out of the office store…</p>}
      {c && since && since.count > 0 && (
        <div className="stack-sm" role="status">
          <p className="small">
            <strong>{[
              amds.length ? (amds.length === 1 ? "1 amendment" : `${amds.length} amendments`) : "",
              nRec ? (nRec === 1 ? "1 new or changed record" : `${nRec.toLocaleString("en-GB")} new or changed records`) : "",
            ].filter(Boolean).join(" and ")}</strong> in the office
            since the copy{since.new.length > 0 && since.changed.length > 0 ? ` (${since.new.length} new, ${since.changed.length} changed)` : ""}.
            {since.sealed ? ` The copy is sealed, so ${since.count === 1 ? "it stays" : "they stay"} out of it.` : ""}
          </p>
          {amds.map((a) => <p key={a.id} className="small">{(a.what.charAt(0).toUpperCase() + a.what.slice(1)).replace(/\.?$/, "")} ({day(a.on)}).</p>)}
          {!since.sealed && c.state === "open" && (
            <div className="row"><button type="button" className="btn" onClick={pullIn} disabled={pulling}>
              {pulling ? "Pulling in…" : since.count === 1 ? "Pull it in" : "Pull them in"}
            </button></div>
          )}
        </div>
      )}
      {since?.amendmentsError && <p className="small" role="status">The office&rsquo;s amendments could not be read: {since.amendmentsError}</p>}
      {pulled && <p className="small" role="status">{pulled}</p>}
      {pullErr && <p className="small" role="alert">It was not pulled in: {pullErr.replace(/\.?$/, "")}. Try again.</p>}
      {c && c.state !== "none" && (
        <details id="copy-details">
          <summary>
            <span>{shipped ? "Sealed when this site was built" : <>{c.state === "sealed" ? "Sealed" : "Worked in"} <span className="mono">{place}</span></>}{match && <> · {match}</>}{c.state === "sealed" && !c.inBrowser && c.seal?.sealSha256 && <> · anyone can check it again</>}</span>
          </summary>
          <div className="stack-sm copy-body">
          <p className="small">
            This case is worked in its own Relate {c.inBrowser ? "graph" : "file"}{where}: {(c.records ?? 0).toLocaleString("en-GB")} records about{" "}
            {nFirms === 1 ? "this firm" : `${nFirms} firms`} (the firm, what is linked to it, and what those links name),{" "}
            {c.copiedWith === "relate pull"
              ? <>copied with <span className="mono" style={{ whiteSpace: "nowrap" }}>relate pull</span> from {c.source}, the office store.</>
              : <>copied from the {c.source === "demo file" ? "demo file (playing the office store)" : `office store (${c.source})`}.</>}{" "}
            The office store is only read.
          </p>
          <p className="small">The office store finds cases for the whole economy; this case is worked in its own Relate {c.inBrowser ? "graph" : "file"}; you decide.</p>
          {!c.inBrowser && c.model && (
            <p className="small">
              Relate holds this file to Tracelink&rsquo;s model (version <span className="mono">{c.model}</span>): a record without its key, a value
              of the wrong type or a link with the wrong ends is refused.
            </p>
          )}
          {!c.inBrowser && !c.model && c.modelProblem && (
            <p className="small muted">Tracelink&rsquo;s model could not be stored in this file, so Relate does not hold it to the model: {c.modelProblem}</p>
          )}
          {c.madeBy === "demo setup" && c.state === "open" && (
            <p className="note-line">This copy was made by the demo setup when this server first started.</p>
          )}
          {c.pullFailed && (
            <p className="small muted">Relate&rsquo;s own <span className="mono">relate pull</span> did not work ({c.pullFailed.replace(/^relate pull (failed|did not run): /, "")}), so Tracelink&rsquo;s own copier made the copy over Bolt.</p>
          )}
          {c.check && (
            <p className="small">
              {c.check.same ? <span aria-hidden="true">✓ </span> : <strong>Warning: </strong>}
              The nine checks, run again on the copy, give {c.check.same ? "the same result as" : "a different result from"} the office store
              {c.check.findings === 0 ? ": nothing for this firm." : <> ({c.check.findings === 1 ? "one finding" : `${c.check.findings} findings`}: {c.check.checks.map((id) => names[id] ? `${id} ${names[id]}` : id).join("; ")}).</>}
            </p>
          )}
          {(nFirms > 1 || (c.matchedIn?.length ?? 0) > 0) && c.why && (
            <details>
              <summary className="small">{(c.matchedIn?.length ?? 0) > 0 ? "Which firms and entries came along" : "Which firms came along"}</summary>
              <ul className="plain small stack-sm" style={{ marginTop: 6 }}>
                {c.why.peers.length > 0 && <li>On a finding with it: <span className="mono">{c.why.peers.join(", ")}</span></li>}
                {c.why.register.length > 0 && <li>Share a director, address or account: <span className="mono">{c.why.register.join(", ")}</span></li>}
                {c.why.payments.length > 0 && <li>Paid it or were paid by it: <span className="mono">{c.why.payments.join(", ")}</span></li>}
                {(c.matchedIn?.length ?? 0) > 0 && <li>Reached by a possible same-entry match, copied in and marked as pulled: <span className="mono">{c.matchedIn!.join(", ")}</span></li>}
              </ul>
            </details>
          )}
          {c.state === "open" && <p className="note-line">The copy is sealed when the case is closed, in Next step.</p>}
          {c.state === "sealed" && c.seal && (
            <div className="stack-sm">
              <p className="small">
                <strong>Sealed copy</strong>, {c.seal.sealedAt.replace("T", " ").replace("Z", " UTC")}. Nothing can be added to it, and its
                fingerprint lets anyone check later that it has not changed.
              </p>
              {shipped && (
                <p className="small">
                  Its plain export and seal are part of this site: <a href={`data/demo/${c.ref}.json`} download>{c.ref}.json</a> and{" "}
                  <a href={`data/demo/${c.ref}.seal.json`} download>{c.ref}.seal.json</a>. &ldquo;Check this case again&rdquo;, in the closed line, checks them in your browser.
                </p>
              )}
              {!c.inBrowser && !shipped && c.seal.sealSha256 && (<>
                <p className="small">
                  Anyone reviewing the decision can open the exact records the officer saw and run the checks again, with one command
                  (the fingerprint after <span className="mono">--expect</span> makes sure it is the office's seal).
                </p>
                <code className="cmd-line">
                  python -m tracelink.verify_case {c.file?.replace(/\.rl$/, ".seal.json")} --expect {c.seal.sealSha256}
                </code>
              </>)}
              <details id="copy-fingerprints">
                <summary className="small">Fingerprints{c.inBrowser || shipped ? "" : " and how to open it"}</summary>
                <div className="stack-sm" style={{ marginTop: 6 }}>
                  {c.seal.sealSha256 && (
                    <p className="small">Seal, covering everything below, the checks' result and the decisions (sha256):{" "}
                      <span className="mono fingerprint">{c.seal.sealSha256}</span></p>
                  )}
                  {c.seal.sha256 && (
                    <p className="small">File (sha256): <span className="mono fingerprint">{c.seal.sha256}</span></p>
                  )}
                  <p className="small">
                    {c.inBrowser ? "Export" : shipped ? "Plain export" : <>Plain export <span className="mono">{c.file?.replace(/\.rl$/, ".json")}</span></>} (sha256):{" "}
                    <span className="mono fingerprint">{c.seal.exportSha256}</span>
                  </p>
                  {!c.inBrowser && !shipped && <p className="note-line">Open it: <span className="mono">relate --read-only -d {c.file}</span></p>}
                </div>
              </details>
            </div>
          )}
          {since?.fixed && <p className="note-line">On this demo the office store is a fixed file, so nothing new can arrive in it after the copy.</p>}
          {shipped && <p className="note-line">This copy was made, closed and sealed by the demo setup when this site was built; here it is read-only.</p>}
          {c.inBrowser && <p className="note-line">On this demo the copy is an in-memory Relate graph in your browser and goes when you close the page; the server keeps a file per case.</p>}
          </div>
        </details>
      )}
    </section>
  );
}
