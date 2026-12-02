import { useEffect, useState } from "react";
import { caseCopy, type CaseCopy } from "../data";

/** The case's own Relate file: copied out of the office store when the case opens, sealed when it closes. */
export function CaseCopyCard({ firm, names = {} }: { firm: string; names?: Partial<Record<string, string>> }) {
  const [c, setC] = useState<CaseCopy | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [asking, setAsking] = useState(false);

  useEffect(() => {
    let live = true;
    setC(null);
    setErr(null);
    setAsking(false);
    caseCopy(firm, "open").then((r) => {
      if (!live) return;
      if (r.ok) setC(r.data);
      else setErr(r.message);
    });
    return () => { live = false; };
  }, [firm]);

  const seal = async () => {
    setBusy(true);
    const r = await caseCopy(firm, "seal");
    setBusy(false);
    setAsking(false);
    if (r.ok) setC(r.data);
    else setErr(r.message);
  };

  const where = c?.inBrowser ? "" : <>, <span className="mono">{c?.file}</span></>;
  const nFirms = c?.firms?.length ?? 0;
  return (
    <section className="card stack-sm" aria-labelledby="copy-h" aria-busy={!c && !err}>
      <h2 id="copy-h" style={{ fontSize: 20 }}>Case copy in Relate</h2>
      {err && <p className="small" role="alert">The case copy could not be made: {err}</p>}
      {!c && !err && <p className="small muted" role="status">Copying this case out of the office store…</p>}
      {c && c.state !== "none" && (
        <>
          <p className="small">
            This case is worked in its own Relate {c.inBrowser ? "graph" : "file"}{where}: {(c.records ?? 0).toLocaleString("en-GB")} records about{" "}
            {nFirms === 1 ? "this firm" : `${nFirms} firms`} (the firm, what is linked to it, and what those links name), copied from the{" "}
            {c.source === "demo file" ? "demo file (playing the office store)" : `office store (${c.source})`}. The office store is only read.
          </p>
          {c.check && (
            <p className="small">
              {c.check.same ? <span aria-hidden="true">✓ </span> : <strong>Warning: </strong>}
              The nine checks, run again on the copy, give {c.check.same ? "the same result as" : "a different result from"} the office store
              {c.check.findings === 0 ? ": nothing for this firm." : <> ({c.check.findings === 1 ? "one finding" : `${c.check.findings} findings`}: {c.check.checks.map((id) => names[id] ? `${id} ${names[id]}` : id).join("; ")}).</>}
            </p>
          )}
          {nFirms > 1 && c.why && (
            <details>
              <summary className="small">Which firms came along</summary>
              <ul className="plain small stack-sm" style={{ marginTop: 6 }}>
                {c.why.peers.length > 0 && <li>On a finding with it: <span className="mono">{c.why.peers.join(", ")}</span></li>}
                {c.why.register.length > 0 && <li>Share a director, address or account: <span className="mono">{c.why.register.join(", ")}</span></li>}
                {c.why.payments.length > 0 && <li>Paid it or were paid by it: <span className="mono">{c.why.payments.join(", ")}</span></li>}
              </ul>
            </details>
          )}
          {c.state === "open" && (
            asking ? (
              <div className="stack-sm">
                <p className="small">Sealing closes the copy for good and records its fingerprint. Nothing can be added to it afterwards.</p>
                <div className="row">
                  <button type="button" className="btn primary" onClick={seal} disabled={busy}>{busy ? "Sealing…" : "Seal for good"}</button>
                  <button type="button" className="btn ghost" onClick={() => setAsking(false)} disabled={busy}>Cancel</button>
                </div>
              </div>
            ) : (
              <div className="row"><button type="button" className="btn" onClick={() => setAsking(true)}>Close and seal the copy</button></div>
            )
          )}
          {c.state === "sealed" && c.seal && (
            <div className="stack-sm">
              <p className="small">
                <strong>Sealed copy</strong>, {c.seal.sealedAt.replace("T", " ").replace("Z", " UTC")}. Nothing can be added to it, and its
                fingerprint lets anyone check later that it has not changed.
              </p>
              <details>
                <summary className="small">Fingerprints{c.inBrowser ? "" : " and how to open it"}</summary>
                <div className="stack-sm" style={{ marginTop: 6 }}>
                  {c.seal.sha256 && (
                    <p className="small">File (sha256): <span className="mono fingerprint">{c.seal.sha256}</span></p>
                  )}
                  <p className="small">
                    {c.inBrowser ? "Export" : <>Plain export <span className="mono">{c.file?.replace(/\.rl$/, ".json")}</span></>} (sha256):{" "}
                    <span className="mono fingerprint">{c.seal.exportSha256}</span>
                  </p>
                  {!c.inBrowser && <p className="note-line">Open it: <span className="mono">relate --read-only -d {c.file}</span></p>}
                </div>
              </details>
            </div>
          )}
          {c.inBrowser && <p className="note-line">On this demo the copy is an in-memory Relate graph in your browser and goes when you close the page; the server keeps a file per case.</p>}
        </>
      )}
    </section>
  );
}
