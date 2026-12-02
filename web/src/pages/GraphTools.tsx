import { useEffect, useId, useState } from "react";
import { exportColumns, exportCsv, type ExportColumns, type ExportSel, type ExportShape, type ViewSummary } from "../data";
import { monthShort, monthWords } from "../graphTools";

/* The drawing's research-86 controls (map #147, step 11): the time strip (Bloom's Slicer, §2), saved views (§3) and
 * CSV export (§4). They live inside the drawing block, so every page that shows the drawing gets them. */

/** The time strip under the drawing: a histogram of records per month and one slider for "as it stood at" (T1–T4). */
export function TimeStrip({ months, counts, at, onAt, shown, total, later, undated, dots, onClose }: {
  months: string[]; counts: number[]; at: number; onAt: (i: number) => void;
  shown: number; total: number; later: number; undated: number; dots: number; onClose: () => void;
}) {
  const id = useId();
  const top = Math.max(1, ...counts);
  const m = months[at];
  // Step 19: one plain status under the slider, always shown: active, faint and undated lines (and dots left faint).
  const status = `End of ${monthWords(m)}: ${shown} of ${total} ${total === 1 ? "link" : "links"} active`
    + (later > 0 ? ` · ${later} faint (not started yet or already ended)` : "")
    + (dots > 0 ? ` · ${dots === 1 ? "1 dot" : `${dots} dots`} faint with ${dots === 1 ? "its" : "their"} lines` : "")
    + (undated > 0 ? ` · ${undated === 1 ? "1 has" : `${undated} have`} no date and always ${undated === 1 ? "shows" : "show"}` : "");
  // Announced politely once the slider rests (release or a short pause), not on every step.
  const [said, setSaid] = useState(status);
  useEffect(() => { const t = setTimeout(() => setSaid(status), 700); return () => clearTimeout(t); }, [status]);
  return (
    <section className="rel-time" aria-labelledby={`${id}-h`}>
      <div className="rel-time-head">
        <h3 className="h-small" id={`${id}-h`}>As at the end of {monthWords(m)}</h3>
        <button type="button" className="btn" onClick={onClose}>Close and show all</button>
      </div>
      <svg className="rel-time-bars" viewBox={`0 0 ${months.length} 32`} preserveAspectRatio="none" aria-hidden="true">
        {counts.map((c, i) => c > 0 && (
          <rect key={months[i]} className={i <= at ? "on" : undefined} x={i + 0.12} width={0.76} y={32 - Math.max(3, (c / top) * 32)} height={Math.max(3, (c / top) * 32)} />
        ))}
      </svg>
      <input
        type="range" className="rel-time-range" min={0} max={months.length - 1} step={1} value={at}
        aria-label="Month to show the drawing as at" aria-valuetext={monthWords(m)}
        onChange={(e) => onAt(Number(e.target.value))}
      />
      <div className="rel-time-ends small muted" aria-hidden="true"><span>{monthShort(months[0])}</span><span>{monthShort(months[months.length - 1])}</span></div>
      <p className="small rel-time-status">{status}</p>
      <span className="sr-only" role="status">{said}</span>
      <p className="small muted rel-time-key">
        <span className="rel-nodate">no date</span> Lines without a date always show. Faint lines had not started yet, or had already ended, at the end of the month.
      </p>
    </section>
  );
}

/** Saved views: save this drawing under a name; open or delete one (contract "Workspace"). */
export function ViewsPanel({ views, me, busy, defaultName, onSave, onOpen, onDelete, onClose }: {
  views: ViewSummary[]; me: string; busy: boolean; defaultName: string;
  onSave: (name: string) => void; onOpen: (v: ViewSummary) => void; onDelete: (v: ViewSummary) => void; onClose: () => void;
}) {
  const id = useId();
  const [name, setName] = useState(defaultName);
  const [sure, setSure] = useState<string | null>(null);
  useEffect(() => setName(defaultName), [defaultName]);
  return (
    <section className="rel-panel stack-sm" aria-labelledby={`${id}-h`}>
      <div className="rel-time-head">
        <h3 className="h-small" id={`${id}-h`}>Saved views</h3>
        <button type="button" className="btn" onClick={onClose}>Close</button>
      </div>
      <form className="rel-save" onSubmit={(e) => { e.preventDefault(); if (name.trim()) onSave(name.trim()); }}>
        <label htmlFor={`${id}-n`} className="small">Save this drawing as</label>
        <div className="rel-save-row">
          <input id={`${id}-n`} value={name} maxLength={120} onChange={(e) => setName(e.target.value)} />
          <button type="submit" className="btn primary" disabled={busy || !name.trim()}>Save view</button>
        </div>
        <p className="note-line">Keeps the dots, where they sit, pins, hidden dots, colours and the time window.</p>
      </form>
      {views.length === 0 ? (
        <p className="muted small">No saved views yet.</p>
      ) : (
        <ul className="rel-views">
          {views.map((v) => {
            const here = v.caseRef === me;
            return (
              <li key={v.id}>
                <div className="rel-view-name">{v.name}</div>
                <div className="note-line">
                  {v.caseRef ?? "no case"} · {v.nodeCount === 1 ? "1 dot" : `${v.nodeCount} dots`} · {v.mine ? "yours" : `shared by ${v.owner}`} · {v.updatedAt.slice(0, 16).replace("T", " ")}
                </div>
                <div className="rel-actions">
                  {here ? (
                    <button type="button" className="btn" disabled={busy} onClick={() => onOpen(v)} aria-label={`Open view ${v.name}`}>Open</button>
                  ) : v.caseRef ? (
                    <a className="btn" href={`#/case/${v.caseRef}`}>Go to {v.caseRef}</a>
                  ) : null}
                  {v.mine && (sure === v.id ? (
                    <>
                      <button type="button" className="btn" disabled={busy} onClick={() => { setSure(null); onDelete(v); }}>Delete for good</button>
                      <button type="button" className="btn ghost" onClick={() => setSure(null)}>Keep</button>
                    </>
                  ) : (
                    <button type="button" className="btn ghost" onClick={() => setSure(v.id)} aria-label={`Delete view ${v.name}`}>Delete</button>
                  ))}
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}

const SHAPES: { shape: ExportShape; words: string }[] = [
  { shape: "graph", words: "Lines with both ends" },
  { shape: "nodes", words: "Dots" },
  { shape: "relationships", words: "Lines" },
];

/** CSV export of what is drawn (research 86 §4 E2, E4): the server rebuilds the rows and logs the export. */
export function ExportPanel({ sel, onDone, onClose }: { sel: ExportSel; onDone: (words: string) => void; onClose: () => void }) {
  const id = useId();
  const [cols, setCols] = useState<ExportColumns | null>(null);
  const [err, setErr] = useState("");
  const [shape, setShape] = useState<ExportShape>("graph");
  const [busy, setBusy] = useState(false);
  const selKey = JSON.stringify(sel);
  useEffect(() => {
    let live = true;
    setCols(null); setErr("");
    exportColumns(sel).then((a) => {
      if (!live) return;
      if (!a.ok) { setErr(a.message); return; }
      setCols(a.data);
      const first = SHAPES.find((s) => a.data.shapes[s.shape]?.available);
      if (first) setShape(first.shape);
    });
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selKey]);
  const download = async () => {
    setBusy(true);
    const x = await exportCsv(shape, sel);
    setBusy(false);
    if (!x.ok) { setErr(x.message); return; }
    const url = URL.createObjectURL(x.blob);
    const a = document.createElement("a");
    a.href = url; a.download = x.file;
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    onDone(`Saved ${x.file}: ${x.rows === 1 ? "1 row" : `${x.rows} rows`}${x.id ? ` (export ${x.id}, logged)` : ""}.${x.missing ? ` ${x.missing === 1 ? "1 item" : `${x.missing} items`} the records no longer hold ${x.missing === 1 ? "was" : "were"} left out.` : ""}`);
  };
  return (
    <section className="rel-panel stack-sm" aria-labelledby={`${id}-h`}>
      <div className="rel-time-head">
        <h3 className="h-small" id={`${id}-h`}>Export what is drawn</h3>
        <button type="button" className="btn" onClick={onClose}>Close</button>
      </div>
      {err ? (
        <p className="small" role="alert">The export did not run: {err}.</p>
      ) : !cols ? (
        <p className="muted small" role="status">Counting the rows…</p>
      ) : (
        <>
          <fieldset className="rel-shapes">
            <legend className="small">Which table</legend>
            {SHAPES.map((s) => {
              const sh = cols.shapes[s.shape];
              return (
                <label key={s.shape} className="small">
                  <input type="radio" name={`${id}-s`} value={s.shape} checked={shape === s.shape} disabled={!sh?.available} onChange={() => setShape(s.shape)} />
                  {" "}{s.words} · {sh ? `${sh.rows === 1 ? "1 row" : `${sh.rows} rows`}, ${sh.columns.length} columns` : "not offered"}
                </label>
              );
            })}
          </fieldset>
          {cols.missing > 0 && <p className="note-line">{cols.missing === 1 ? "1 item" : `${cols.missing} items`} drawn are not in the records the server reads, and will be left out.</p>}
          <p className="note-line">Hidden dots and items outside the time window stay out. A possible link is marked "Possible: ask". Each export is logged.</p>
          <p><button type="button" className="btn primary" disabled={busy || !cols.shapes[shape]?.available} onClick={download}>Download CSV</button></p>
        </>
      )}
    </section>
  );
}
