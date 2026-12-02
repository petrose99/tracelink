import { useEffect, useId, useState } from "react";
import { monthShort, monthWords } from "../graphTools";

/* The drawing's time strip (map #147, step 11; Bloom's Slicer). It sits behind "More tools" in the drawing's toolbar. */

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
