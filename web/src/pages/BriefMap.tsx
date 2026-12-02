import { useEffect, useMemo, useRef, useState } from "react";
import type { NeoGraphView } from "../graphView";
import { loadDrawing, type Drawing, type GraphAnswer } from "../data";
import { litFor, useClaimPoint } from "../claimPoint";
import { RelDrawing, loadStyles, visiblePart, type Sel } from "./RelDrawing";
import { countKinds } from "./BriefPanel";

const NONE = new Set<string>();
const quote = (s: string) => (s.length > 90 ? `${s.slice(0, 87).trimEnd()}…` : s);

/** 4y: beside the brief (wide screens), the case drawing; a line of the brief that is pointed at lights exactly the
 * records it cites. Shown only once a brief is out. */
export function BriefMap({ firm }: { firm: string }) {
  const cp = useClaimPoint();
  const [a, setA] = useState<GraphAnswer<Drawing> | null>(null);
  const styles = useMemo(loadStyles, []);
  const on = !!cp?.brief && cp.wide;
  useEffect(() => {
    if (!on) return;
    let live = true;
    loadDrawing(firm).then((x) => live && setA(x));
    return () => { live = false; };
  }, [firm, on]);
  const d = a?.state === "ok" ? a.data : null;
  const view = useRef<NeoGraphView | null>(null);
  // Fit the whole drawing once its layout has settled, so the small frame shows every dot.
  useEffect(() => {
    if (!d || !on) return;
    if (view.current) view.current.searchBar = false;
    const ts = [600, 1500, 3000].map((ms) => window.setTimeout(() => { if (view.current) { view.current.searchBar = false; view.current.fit(false); } }, ms));
    return () => ts.forEach((t) => window.clearTimeout(t));
  }, [d, on]);
  const part = useMemo(() => (d ? visiblePart(d, Math.max(0, ...d.nodes.map((n) => n.step))) : null), [d]);
  const active = cp?.hover ?? cp?.pinned ?? null;
  // And again (no animation) whenever the line pointed at changes, so the lit records are in the frame.
  useEffect(() => {
    const ts = [0, 400, 1200].map((ms) => window.setTimeout(() => view.current?.fit(false), ms));
    return () => ts.forEach((t) => window.clearTimeout(t));
  }, [active]);
  const lit = useMemo(() => (d && active && cp?.brief ? litFor(d, active.refs, cp.brief.records) : null), [d, active, cp?.brief]);
  const sel: Sel = lit && (lit.nodes.length || lit.edges.length) ? { t: "many", nodes: lit.nodes, edges: lit.edges } : null;
  const out = useMemo(() => {
    if (!lit || !part) return NONE;
    const n = new Set(lit.nodes), e = new Set(lit.edges);
    return new Set([...part.nodes.filter((x) => !n.has(x.key)).map((x) => x.key), ...part.edges.filter((x) => !e.has(x.key)).map((x) => x.key)]);
  }, [lit, part]);
  if (!on || !cp?.brief) return null;
  const recs = cp.brief.records;
  const kinds = (ids: string[]) => countKinds(ids.map((r) => recs[r]?.kind).filter((k): k is string => !!k));

  return (
    <section className="card stack-sm brief-map" aria-labelledby="bmap-h">
      <h2 id="bmap-h" style={{ fontSize: 20 }}>Records behind the brief</h2>
      {!part ? (
        <p className="small muted" role="status">{a && a.state !== "ok" ? "The drawing did not load here; the record buttons under each line open the records it cites." : "Drawing the case…"}</p>
      ) : (
        <>
          <RelDrawing d={d!} part={part} sel={sel} onSelect={() => {}} onExpand={() => {}} narrow={false} styles={styles}
            mode="force" grewFrom={null} out={out} handle={view}
            label={`Records behind the brief on ${firm}: ${part.nodes.length} dots, ${part.edges.length} lines. Point at a line of the brief to light up the records it cites.`} />
          <div className="small brief-map-say" role="status">
            {!active ? (
              <p className="muted">Point at a line of the brief, or press it, to light up the records it cites here. Press it again or Esc to clear.</p>
            ) : (
              <>
                <p><strong>Lit:</strong> “{quote(active.text)}”</p>
                <p className="muted">
                  {lit && lit.drawn.length ? <>{kinds(lit.drawn)}{lit.edges.length ? `, drawn as ${lit.edges.length === 1 ? "1 line" : `${lit.edges.length} lines`}` : " in the drawing"}.</> : null}
                  {lit && lit.missing.length ? <> {kinds(lit.missing) || `${lit.missing.length} records`} {lit.missing.length === 1 ? "is" : "are"} not a line here{lit.nodes.length ? "; the parties it names are lit" : ""}.</> : null}
                </p>
              </>
            )}
          </div>
        </>
      )}
    </section>
  );
}
