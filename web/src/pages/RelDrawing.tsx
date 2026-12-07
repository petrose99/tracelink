import { memo, useEffect, useMemo, useRef, useState, type KeyboardEvent, type MutableRefObject, type ReactNode } from "react";
import { DealingsPanel, dealsWith } from "./Dealings";
import { loadNodeInfo, loadSchema, type Dealings, type DrawEdge, type DrawNode, type Drawing, type ExpandFilter, type GNodeInfo, type GSchema, type GraphAnswer } from "../data";
import { CLOSED, graphId, kindKeyOfLabel, opens } from "../graphSource";
import { hubCount, kindWord, nodeName, ringLayout, tableOrder } from "../relLayout";
import {
  KIND_ORDER, PALETTE, hasDirection, kindName as kindWordOf, noteLabel, SIZE_STEPS, radiusOf, styleOf, swatchOf,
  type CaptionKey, type KindKey, type KindStyle, type StyleRules, type Swatch,
} from "../graphStyle";
import { NeoGraphView, PERF, type LayoutMode } from "../graphView";
import { ICONS, iconOf, type IconName } from "../graphIcons";
import { lineSpan } from "../graphTools";
import { TABLE_CAP, caseTableOrder } from "../tableOrder";

/** A line with no date (no start month): the time strip never fades it (step 19 marks it "no date"). */
const undated = (e: DrawEdge) => lineSpan(e).from === null;

/* The Relationships drawing (map #147, #155; redrawn in Neo4j's style, research 85; DESIGN.md The Neo4j Drawing Rule).
 * Drawn only from the API's projection (report 69a: nothing here writes back). Filled circles in a colour per kind with
 * the name inside, thin grey arrows captioned along their length, soft rings for hover and selection, a settled force
 * layout (or a top-down tree), zoom, pan, drag-to-pin, double-click to expand, Shift for multi-select and box select,
 * hide with undo. An inspector column beside it: the legend with counts, or what is selected. One Tab stop with a
 * listbox for the keyboard (research 73 §12); the same links as a table. */

export type Sel = { t: "node"; key: string } | { t: "edge"; key: string } | { t: "many"; nodes: string[]; edges: string[] } | null;
export interface Part { nodes: DrawNode[]; edges: DrawEdge[] }

/** What is on screen: the steps shown so far plus anything expanded, less anything hidden. */
export function visiblePart(d: Drawing, upTo: number, extra: ReadonlySet<string> = new Set(), hidden: ReadonlySet<string> = new Set()): Part {
  const nodes = d.nodes.filter((n) => (n.step <= upTo || extra.has(n.key)) && (n.seed || !hidden.has(n.key))).sort(tableOrder);
  const keys = new Set(nodes.map((n) => n.key));
  const edges = d.edges.filter((e) => keys.has(e.from) && keys.has(e.to) && (e.step <= upTo || extra.has(e.from) || extra.has(e.to)));
  return { nodes, edges };
}
/** The shown part of the answer: steps 0..upTo. */
export const shownPart = (d: Drawing, upTo: number) => visiblePart(d, upTo);

export const selNodes = (s: Sel): string[] => (!s ? [] : s.t === "node" ? [s.key] : s.t === "many" ? s.nodes : []);
export const selEdges = (s: Sel): string[] => (!s ? [] : s.t === "edge" ? [s.key] : s.t === "many" ? s.edges : []);

/** A dot's name in full: the firm's case reference first, so it matches the sentence above the drawing. */
export function nodeText(n: DrawNode): string {
  const name = nodeName(n);
  const hub = hubCount(n);
  if (n.seed) return n.asked ? `This case, the one asked: ${name}` : `This case: ${name}`;
  if (n.kind === "firm" && n.ref && n.label) return `${n.ref} ${n.label}`;
  return hub ? `${name} · ${hub}` : name;
}

export const kindKey = (n: DrawNode): KindKey => (n.seed ? "seed" : n.glabel ? `l:${n.glabel}` : n.kind);
/** A dot's kind in words: the graph label's word for a record ("VAT return"), else the drawing kind's. */
const kindOfNode = (n: DrawNode) => (n.glabel ? kindWordOf(kindKey(n)) : kindWord(n.kind));

/** A line's caption on the drawing: a summed line (payments or invoices, one line per direction) carries its count,
 * "Pays · 4", as Bloom's grouped relationship does (4zx2). */
export const lineCaption = (e: DrawEdge): string =>
  e.n > 1 && (e.total != null || (e.byMonth?.length ?? 0) > 0) ? `${e.label} · ${e.n}` : e.label;

function captionFor(n: DrawNode, by: CaptionKey): string {
  if (by === "kind") return n.seed ? "This case" : kindOfNode(n);
  if (by === "ref") return n.ref ?? nodeName(n);
  return n.seed ? (n.asked ? `${nodeName(n)} · the one asked` : nodeName(n)) : nodeText(n);
}

/** "Same bank account, from a record: Firm D" — what a line says in words (keyboard, screen readers, the detail). */
export function edgeWords(e: DrawEdge, byKey: Map<string, DrawNode>): string {
  const a = byKey.get(e.from), b = byKey.get(e.to);
  const how = e.status === "possible" ? "a possible link, not a finding" : e.n === 1 ? "from 1 record" : `from ${e.n} records`;
  return `${a ? nodeName(a) : "?"} to ${b ? nodeName(b) : "?"}: ${e.label} (${how})`;
}

/* ---------- Style rules, kept per viewer (P19) ---------- */

const STYLE_KEY = "tracelink.graphStyle.v2";   // v2: the palette was replaced (4z), so v1 colour numbers mean other colours
export function loadStyles(): StyleRules {
  try { return JSON.parse(localStorage.getItem(STYLE_KEY) ?? "{}") as StyleRules; } catch { return {}; }
}
export function saveStyles(s: StyleRules) {
  try { localStorage.setItem(STYLE_KEY, JSON.stringify(s)); } catch { /* private window: the style lasts this visit */ }
}

/* ---------- The drawing ---------- */

/** Above this many dots the hidden listbox holds only the active option, and the hidden table copy holds this many
 * rows (research 87). */
const SR_WINDOW = 300, SR_ROWS = 500;

/** Dots' places to put back (a saved view): applied once per `n`, after the data it belongs to is drawn. */
export interface Placement { n: number; positions: Record<string, [number, number]>; pinned: string[] }

export function RelDrawing({ d, part, sel, onSelect, onExpand, label, narrow, styles, mode, grewFrom, out, dim, stepOf, handle, place }: {
  d: Drawing; part: Part; sel: Sel; onSelect: (s: Sel) => void; onExpand: (key: string) => void; label: string;
  narrow: boolean; styles: StyleRules; mode: LayoutMode; grewFrom: string | null;
  /** Dots and lines outside the time window: faint and not clickable. */
  out?: ReadonlySet<string>;
  /** While a route is open (4zy): everything not on it, drawn at 25% and still clickable. */
  dim?: ReadonlySet<string>;
  /** While a route is open: the route's lines and their step number, put before the caption ("1 · Director"). */
  stepOf?: ReadonlyMap<string, number>;
  /** The view engine, for the panel around it (saved views read positions and pins). */
  handle?: MutableRefObject<NeoGraphView | null>;
  place?: Placement | null;
}) {
  const box = useRef<HTMLDivElement>(null);
  const view = useRef<NeoGraphView | null>(null);
  const placed = useRef(-1);
  const [focus, setFocus] = useState<string | null>(null);
  const [pins, setPins] = useState<string[]>([]);
  const { nodes, edges } = part;
  const selRef = useRef(sel); selRef.current = sel;
  const cb = useRef({ onSelect, onExpand }); cb.current = { onSelect, onExpand };

  // One view per mount; data, style, selection and mode only update it.
  useEffect(() => {
    if (!box.current) return;
    const v = new NeoGraphView(box.current, {
      pick: (t, additive) => {
        const cur = selRef.current;
        if (!t) return additive ? undefined : cb.current.onSelect(null);
        if (!additive) return cb.current.onSelect(t.t === "node" ? { t: "node", key: t.key } : { t: "edge", key: t.key });
        const ns = new Set(selNodes(cur)), es = new Set(selEdges(cur));
        const set = t.t === "node" ? ns : es;
        if (set.has(t.key)) set.delete(t.key); else set.add(t.key);
        cb.current.onSelect(collapse([...ns], [...es]));
      },
      box: (keys, additive) => {
        const ns = new Set(additive ? selNodes(selRef.current) : []);
        keys.forEach((k) => ns.add(k));
        cb.current.onSelect(collapse([...ns], additive ? selEdges(selRef.current) : []));
      },
      expand: (k) => cb.current.onExpand(k),
      pins: setPins,
    });
    v.narrow = narrow;
    view.current = v;
    if (handle) handle.current = v;
    placed.current = -1;
    return () => { v.kill(); view.current = null; if (handle?.current === v) handle.current = null; };
  }, [narrow]);

  const maxCount = useMemo(() => Math.max(0, ...d.nodes.map((n) => n.count ?? 0)), [d]);
  // The layout mode before the data, so a saved view's places (applied with the data) are not undone by the switch.
  useEffect(() => { view.current?.setMode(mode); }, [mode]);
  useEffect(() => {
    const v = view.current;
    if (!v) return;
    const ring = ringLayout(d, nodes, edges);
    v.seedPos = (id) => { const p = ring.get(id); return p ? { x: p.x * 160, y: p.y * 160 } : { x: 0, y: 0 }; };
    v.setData(
      nodes.map((n) => {
        const k = kindKey(n), st = styleOf(styles, k);
        return { key: n.key, caption: captionFor(n, st.caption), r: radiusOf(st, n.count, maxCount), swatch: swatchOf(styles, k), title: nodeText(n),
          icon: iconOf(k), kind: kindOfNode(n).replace(/\s*\(.*\)$/, "").toLowerCase(), isCase: n.seed };
      }),
      edges.map((e) => ({ key: e.key, from: e.from, to: e.to, caption: stepOf?.has(e.key) ? `${stepOf.get(e.key)} · ${lineCaption(e)}` : lineCaption(e), arrow: hasDirection(e) })),
      grewFrom,
    );
    if (place && placed.current !== place.n) { placed.current = place.n; v.place(place.positions, place.pinned); }
  }, [d, nodes, edges, styles, maxCount, grewFrom, narrow, place, stepOf]);
  const dimKeys = useMemo(() => [...(dim ?? [])], [dim]);
  useEffect(() => { view.current?.setDim(dimKeys); }, [dimKeys, narrow]);
  const outKeys = useMemo(() => [...(out ?? [])], [out]);
  useEffect(() => { view.current?.setOut(outKeys); }, [outKeys, narrow]);
  useEffect(() => { view.current?.setSelection(selNodes(sel), selEdges(sel)); }, [sel, narrow]);
  useEffect(() => { view.current?.setFocus(focus); }, [focus]);

  // The keyboard (research 73 §12): one Tab stop; Up/Down in table order, Home/End, Right/Left = neighbours, Enter
  // selects (Shift+Enter adds), Esc clears, + / − zoom, 0 fits. The options are visually hidden; focus is drawn as
  // the hover ring.
  const order = useMemo(() => nodes.map((n) => n.key), [nodes]);
  const adjacency = useMemo(() => {
    const at = new Map(order.map((k, i) => [k, i]));
    const m = new Map<string, Set<string>>(order.map((k) => [k, new Set<string>()]));
    for (const e of edges) if (e.from !== e.to) { m.get(e.from)?.add(e.to); m.get(e.to)?.add(e.from); }
    // Neighbours in table order, so Right/Left hop in the same order as the list.
    return new Map([...m].map(([k, s]) => [k, [...s].sort((a, b) => (at.get(a) ?? 0) - (at.get(b) ?? 0))]));
  }, [order, edges]);
  const neighbours = (k: string) => adjacency.get(k) ?? [];
  const focusHop = useRef({ base: "", i: -1 });
  const onKey = (ev: KeyboardEvent<HTMLDivElement>) => {
    const cur = focus ?? (sel?.t === "node" ? sel.key : null);
    const i = cur ? order.indexOf(cur) : -1;
    // Bloom's scene shortcuts (research 86 §8): Ctrl/Cmd+F fits the selection; Ctrl/Cmd+E expands the focused dot.
    // Hide (Ctrl/Cmd+H), hide others, invert and inspect are handled by the panel around the drawing.
    if ((ev.ctrlKey || ev.metaKey) && !ev.altKey && ev.key.toLowerCase() === "f") { view.current?.fit(true, selNodes(sel)); ev.preventDefault(); return; }
    if ((ev.ctrlKey || ev.metaKey) && !ev.shiftKey && ev.key.toLowerCase() === "e" && cur) { onExpand(cur); ev.preventDefault(); return; }
    let next: string | null | undefined;
    switch (ev.key) {
      case "ArrowDown": next = order[Math.min(i + 1, order.length - 1)]; break;
      case "ArrowUp": next = order[Math.max(i - 1, 0)]; break;
      case "Home": next = order[0]; break;
      case "End": next = order[order.length - 1]; break;
      case "ArrowRight": case "ArrowLeft": {
        const base = cur ?? order[0];
        const nb = neighbours(base);
        if (!nb.length) return;
        const at = focusHop.current.base === base ? focusHop.current.i : -1;
        const j = ev.key === "ArrowRight" ? (at + 1) % nb.length : (at - 1 + nb.length) % nb.length;
        focusHop.current = { base, i: j };
        setFocus(nb[j]);
        ev.preventDefault();
        return;
      }
      case "Enter": case " ":
        if (cur) {
          if (ev.shiftKey) { const ns = new Set(selNodes(sel)); if (ns.has(cur)) ns.delete(cur); else ns.add(cur); onSelect(collapse([...ns], selEdges(sel))); }
          else onSelect({ t: "node", key: cur });
        }
        ev.preventDefault(); return;
      case "Escape": onSelect(null); ev.preventDefault(); return;
      case "+": case "=": view.current?.zoomBy(1.3); ev.preventDefault(); return;
      case "-": view.current?.zoomBy(0.7); ev.preventDefault(); return;
      case "0": view.current?.fit(); ev.preventDefault(); return;
      default: return;
    }
    focusHop.current = { base: "", i: -1 };
    ev.preventDefault();
    if (next) setFocus(next);
  };
  const at = useMemo(() => new Map(order.map((k, i) => [k, i])), [order]);
  const optId = (k: string) => `rd-opt-${at.get(k) ?? -1}`;
  const active = focus ?? (sel?.t === "node" ? sel.key : null);
  const picked = new Set(selNodes(sel));

  return (
    <div className="rel-drawing-wrap">
      <div
        className="rel-drawing"
        role="listbox"
        tabIndex={0}
        aria-label={label}
        aria-multiselectable="true"
        aria-activedescendant={active ? optId(active) : undefined}
        onKeyDown={onKey}
        onFocus={() => { if (!focus) setFocus(sel?.t === "node" ? sel.key : order[0] ?? null); }}
        onBlur={() => setFocus(null)}
      >
        <div ref={box} className="rel-canvas" aria-hidden="true" />
        {/* Big drawings (research 87): only the active option is in the DOM, with its place in the whole list
            (aria-setsize/aria-posinset), so a move re-renders one element, not thousands. */}
        {(PERF.react && nodes.length > SR_WINDOW ? nodes.filter((n) => n.key === active) : nodes).map((n) => {
          const nb = neighbours(n.key).length;
          return (
            <div key={n.key} id={optId(n.key)} role="option" aria-selected={picked.has(n.key)} aria-setsize={nodes.length} aria-posinset={(at.get(n.key) ?? 0) + 1} className="sr-only">
              {nodeText(n)}, {n.seed ? "this case" : kindOfNode(n).toLowerCase()}, {nb === 1 ? "1 line" : `${nb} lines`}{out?.has(n.key) ? ", outside the time window" : ""}
            </div>
          );
        })}
      </div>
      <div className="rel-zoom" role="group" aria-label="Zoom">
        <button type="button" className="btn" aria-label="Zoom in" title="Zoom in (+)" onClick={() => view.current?.zoomBy(1.3)}>+</button>
        <button type="button" className="btn" aria-label="Zoom out" title="Zoom out (−)" onClick={() => view.current?.zoomBy(0.7)}>−</button>
        <button type="button" className="btn" aria-label="Fit to the frame" title="Fit (0)" onClick={() => view.current?.fit()}>
          <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true"><path d="M1 5V1h4M9 1h4v4M13 9v4H9M5 13H1V9" fill="none" stroke="currentColor" strokeWidth="1.6" /></svg>
        </button>
      </div>
      {pins.length > 0 && (
        <p className="rel-pins note-line">
          {pins.length === 1 ? "1 dot pinned" : `${pins.length} dots pinned`} ·{" "}
          <button type="button" className="linkish" onClick={() => view.current?.unpin(pins)}>Release</button>
        </p>
      )}
    </div>
  );
}

function collapse(nodes: string[], edges: string[]): Sel {
  if (nodes.length + edges.length === 0) return null;
  if (nodes.length === 1 && !edges.length) return { t: "node", key: nodes[0] };
  if (edges.length === 1 && !nodes.length) return { t: "edge", key: edges[0] };
  return { t: "many", nodes, edges };
}

/* ---------- The inspector: legend (overview) or what is selected (P13, P20) ---------- */

/** A kind's outline icon as inline SVG (the same Lucide paths the drawing strokes), for the legend chips. */
export function KindIcon({ name }: { name: IconName }) {
  return (
    <svg className="chip-icon" viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="2"
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">
      {ICONS[name].map((d) => <path key={d} d={d} />)}
    </svg>
  );
}

export function Chip({ sw, children, onClick, pressed, label, icon }: { sw?: Swatch; children: ReactNode; onClick?: () => void; pressed?: boolean; label?: string; icon?: IconName | null }) {
  const style = sw ? { background: sw.fill, borderColor: sw.border, color: sw.text } : undefined;
  const body = <>{icon && <KindIcon name={icon} />}{children}</>;
  return onClick
    ? <button type="button" className={`chip${sw ? "" : " rel"}`} style={style} onClick={onClick} aria-pressed={pressed} aria-label={label}>{body}</button>
    : <span className={`chip${sw ? "" : " rel"}`} style={style}>{body}</span>;
}

/** The link-type switches' state (step 15): every type in the drawing with its line count (counted before the filter),
 * the types switched off, and the change (undoable in DrawingBlock). */
export interface TypeSwitches { types: [string, number][]; off: ReadonlySet<string>; set: (next: string[], words: string) => void }

/** The link-type filter: lines of a switched-off type go, and so does any dot left with no visible line (a dot that never
 * had a line, such as a lone search pick, stays). The case's own dot always stays. From the graph-share page (4813a7a9). */
export function withoutTypes(p: Part, off: ReadonlySet<string>): Part {
  if (!off.size) return p;
  const edges = p.edges.filter((e) => !off.has(e.label));
  const linked = new Set(edges.flatMap((e) => [e.from, e.to]));
  const hadLine = new Set(p.edges.flatMap((e) => [e.from, e.to]));
  return { nodes: p.nodes.filter((n) => n.seed || linked.has(n.key) || !hadLine.has(n.key)), edges };
}

/** The top of the side panel (step 15, owner decision 1 Dec): this drawing's key. The kinds on screen (pick one to change
 * how it is drawn) and the link types with on/off switches and counts, each with a small "select" action. */
export function Overview({ part, styles, editing, onEdit, onSelect, sw }: {
  part: Part; styles: StyleRules; editing: KindKey | null; onEdit: (k: KindKey | null) => void; onSelect: (s: Sel) => void; sw: TypeSwitches;
}) {
  const present = [...new Set(part.nodes.map(kindKey))];
  const kinds = [...KIND_ORDER, ...present.filter((k) => !KIND_ORDER.includes(k)).sort()]
    .map((k) => ({ k, n: part.nodes.filter((x) => kindKey(x) === k).length })).filter((x) => x.n);
  const { types, off, set } = sw;
  const offList = [...off];
  return (
    <section className="stack-sm" aria-labelledby="rk-h">
      <h3 id="rk-h" className="h-small">This drawing</h3>
      <p className="note-line">Kinds · pick one to change how it is drawn</p>
      <div className="chips">
        <Chip>All ({part.nodes.length})</Chip>
        {kinds.map(({ k, n }) => (
          <Chip key={k} sw={swatchOf(styles, k)} icon={iconOf(k)} pressed={editing === k} onClick={() => onEdit(editing === k ? null : k)} label={`${kindWordOf(k)}, ${n}: change how it is drawn`}>
            {kindWordOf(k)} ({n})
          </Chip>
        ))}
      </div>
      {types.length > 0 && (
        <fieldset className="rel-types">
          <legend className="note-line">Link types · switch each on or off</legend>
          <ul className="plain">
            {types.map(([t, n]) => {
              const on = !off.has(t);
              const keys = on ? part.edges.filter((e) => e.label === t).map((e) => e.key) : [];
              return (
                <li key={t}>
                  <label className={`rel-type${on ? "" : " is-off"}`}>
                    <input type="checkbox" checked={on} onChange={() => set(on ? [...offList, t] : offList.filter((x) => x !== t), `${t} lines ${on ? "hidden" : "shown again"}.`)} />
                    {t} <span className="muted">({n})</span>
                  </label>
                  {keys.length > 0 && (
                    <button type="button" className="linkish rel-type-sel" onClick={() => onSelect(keys.length === 1 ? { t: "edge", key: keys[0] } : { t: "many", nodes: [], edges: keys })}
                      aria-label={`Select the ${keys.length === 1 ? "1 line" : `${keys.length} lines`} of ${t}`}>select</button>
                  )}
                </li>
              );
            })}
          </ul>
          {off.size > 0 && (
            <p className="small">
              {off.size === 1 ? "1 link type is" : `${off.size} link types are`} off, with any dot left without a line.{" "}
              <button type="button" className="btn" onClick={() => set([], "All link types shown again.")}>Show all link types</button>
            </p>
          )}
        </fieldset>
      )}
    </section>
  );
}

const fmt = (n: number) => n.toLocaleString("en-GB");
const FAMILY_NAME: Record<string, string> = {
  register: "Company register", bank: "Bank accounts", customs: "Customs", invoices: "Invoices", returns: "Tax returns", questions: "Questions", identity: "Matching",
};
const familyName = (f: string) => FAMILY_NAME[f] ?? f;
/** The data sources, in the panel's order; questions and matching show only when the dot has some. */
const SOURCES = ["register", "bank", "customs", "invoices", "returns"];
const plural = (n: number, one: string, many = `${one}s`) => `${fmt(n)} ${n === 1 ? one : many}`;

/** The schema answer, asked quietly (step 15): the panel shows nothing of it until "The whole graph" is opened, but its
 * `families` say which sources are loaded. 202 → asked again after `retryAfter` (clamped 5–60 s). */
function useSchema(): GraphAnswer<GSchema> | null {
  const [a, setA] = useState<GraphAnswer<GSchema> | null>(null);
  useEffect(() => {
    let live = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const ask = () => loadSchema().then((x) => {
      if (!live) return;
      setA(x);
      if (x.state === "ok" && !x.data.ready) timer = setTimeout(ask, Math.min(Math.max(x.data.retryAfter ?? 30, 5), 60) * 1000);
    });
    ask();
    return () => { live = false; clearTimeout(timer); };
  }, []);
  return a;
}

/** The side panel below the key or the selection (step 15, owner decision 1 Dec, refined): "More about this firm", one
 * line per source about this dot's own links in the graph with a Show (the family expand), then the whole graph folded
 * away. `target` is the selected dot, or the case's firm when nothing (or not one dot) is selected. */
export function GraphPanel({ target, part, styles, expandBy }: {
  target: DrawNode | undefined; part: Part; styles: StyleRules; expandBy: (k: string, f: ExpandFilter, what: string) => void;
}) {
  const schema = useSchema();
  const g = schema?.state === "ok" && schema.data.ready ? schema.data : null;
  const loaded = new Map((g?.families ?? []).map((f) => [f.family, f.loaded]));
  // Schema order fixes each unkinded label's colour before one of its nodes shows (only those: a drawing kind has its own).
  for (const l of g?.labels ?? []) if (!l.layer && l.count > 0 && kindKeyOfLabel(l.label).startsWith("l:")) noteLabel(l.label, l.caption);
  return (
    <>
      {target && <MoreAbout n={target} part={part} loaded={loaded} expandBy={expandBy} />}
      {schema?.state === "ok" && <WholeGraph schema={schema.data} styles={styles} />}
    </>
  );
}

function MoreAbout({ n, part, loaded, expandBy }: {
  n: DrawNode; part: Part; loaded: Map<string, boolean>; expandBy: (k: string, f: ExpandFilter, what: string) => void;
}) {
  const can = opens(n) && !n.hub;
  const [a, setA] = useState<GraphAnswer<GNodeInfo> | null>(null);
  const id = graphId(n.key);
  useEffect(() => {
    setA(null);
    if (!can) return;   // a dot the API does not open: no request (step 12)
    let live = true;
    loadNodeInfo(id).then((x) => live && setA(x));
    return () => { live = false; };
  }, [id, can]);
  if (can && a && a.state !== "ok") return null;   // no graph API (a static site, an older server): nothing to say
  const name = n.seed ? "this firm" : nodeName(n);
  const info = a?.state === "ok" ? a.data : null;
  const fam = info?.byFamily ?? {};
  const drawn = (f: string) => part.edges.filter((e) => e.family === f && (e.from === n.key || e.to === n.key)).length;
  const rows = [...SOURCES, ...["questions", "identity"].filter((f) => (fam[f] ?? 0) > 0)];
  const why = !can ? (n.hub ? "a shared hub is not opened through" : `this dot ${CLOSED}`) : null;
  return (
    <section className="stack-sm rel-more" aria-labelledby="rm-h">
      <h3 id="rm-h" className="h-small">More about {n.seed ? "this firm" : nodeName(n)}</h3>
      {why ? <p className="small">{n.hub ? `${nodeName(n)} is a shared hub: it is not opened through.` : `This dot ${CLOSED}.`}</p>
        : !info && <p className="note-line" role="status">Counting its links in the graph…</p>}
      <ul className="plain rel-sources">
        {rows.map((f) => {
          const c = fam[f] ?? 0, left = Math.max(0, c - drawn(f));
          const words = loaded.get(f) === false ? "not loaded"
            : why ? "cannot be looked at from this dot"
            : !info ? "…"
            : c === 0 ? "nothing found"
            : left > 0 ? `${plural(left, "link")} not drawn yet`
            : `${plural(c, "link")}, all drawn`;
          const off = !!why || !info || loaded.get(f) === false || left === 0;
          const rid = `rm-${f}`;
          return (
            <li key={f}>
              <span id={rid}><span className="rel-source">{familyName(f)}</span>: {words}</span>
              {!off && <button type="button" className="btn rel-source-show" aria-describedby={rid}
                aria-label={`Show the ${familyName(f).toLowerCase()} links of ${n.seed ? `this firm, ${nodeName(n)}` : nodeName(n)}`}
                onClick={() => expandBy(n.key, { family: f }, `${familyName(f).toLowerCase()} links of ${name}`)}>Show</button>}
            </li>
          );
        })}
      </ul>
    </section>
  );
}

/** The whole graph (research 85 P20), folded away on load so it does not compete with the case: which sources the graph
 * holds, why no links to other firms appear when the register and bank accounts are missing, and the kind and link-type
 * counts. The 202 "counting…" note shows only once it is opened. */
function WholeGraph({ schema: g, styles }: { schema: GSchema; styles: StyleRules }) {
  const [open, setOpen] = useState(false);
  const kinds = (g.labels ?? []).filter((l) => !l.layer && l.count > 0);
  const types = (g.relationshipTypes ?? []).filter((t) => t.count > 0);
  // Two labels or types with the same everyday word (Taxpayer and Firm are both "Firm") also show the stored name.
  const named = <T,>(xs: T[], word: (x: T) => string, raw: (x: T) => string) => {
    const seen = new Map<string, number>();
    for (const x of xs) seen.set(word(x), (seen.get(word(x)) ?? 0) + 1);
    return (x: T) => ((seen.get(word(x)) ?? 0) > 1 && word(x) !== raw(x) ? `${word(x)} · ${raw(x)}` : word(x));
  };
  const kindName = named(kinds, (l) => l.caption ?? l.label, (l) => l.label);
  const typeName = named(types, (t) => t.caption ?? t.type, (t) => t.type);
  const fams = (g.families ?? []).filter((f) => SOURCES.includes(f.family));
  const missing = fams.filter((f) => !f.loaded && (f.family === "register" || f.family === "bank")).map((f) => f.family);
  return (
    <details className="stack-sm rel-legend" onToggle={(e) => setOpen((e.target as HTMLDetailsElement).open)}>
      <summary className="note-line">The whole graph</summary>
      {open && (!g.ready ? <p className="note-line" role="status">Counting the whole graph…</p> : (
        <>
          {g.dataAsAt && <p className="note-line">Built {g.dataAsAt.slice(0, 10)}.</p>}
          {fams.length > 0 && (
            <>
              <p className="note-line">What the graph knows</p>
              <ul className="plain small rel-sources">
                {fams.map((f) => <li key={f.family}><span><span className="rel-source">{familyName(f.family)}</span>: {f.loaded ? "loaded" : "not loaded"}</span></li>)}
              </ul>
              {missing.length > 0 && (
                <p className="small">
                  {missing.length === 2 ? "The company register and bank accounts are" : missing[0] === "register" ? "The company register is" : "Bank accounts are"}{" "}
                  not loaded in this graph, so it holds no {missing.length === 2 ? "addresses, people or bank accounts" : missing[0] === "register" ? "addresses or people" : "bank accounts"}.
                  That is why no links to other firms through a shared {missing.length === 2 ? "director, owner, address or account" : missing[0] === "register" ? "director, owner or address" : "account"} appear.
                </p>
              )}
            </>
          )}
          {kinds.length > 0 && (
            <ul className="chips plain" aria-label="Kinds in the whole graph">
              {kinds.map((l) => <li key={l.label}><Chip sw={swatchOf(styles, kindKeyOfLabel(l.label))} icon={iconOf(kindKeyOfLabel(l.label))}>{kindName(l)} ({fmt(l.count)})</Chip></li>)}
            </ul>
          )}
          {types.length > 0 && (
            <ul className="chips plain" aria-label="Link types in the whole graph">
              {types.map((t) => <li key={t.type}><Chip>{typeName(t)} ({fmt(t.count)})</Chip></li>)}
            </ul>
          )}
        </>
      ))}
    </details>
  );
}

/** One node's counts from `GET /api/graph/node/<id>` and the expand menu built from them (research 85 P11; Bloom's
 * "Expand" by relationship type and direction): every type and direction with its count, and each family. Shown only on a
 * dot the API opens (`expandable` not false); an older server that does not know the dot shows nothing here. */
function NodeGraph({ n, expandBy }: { n: DrawNode; expandBy?: (k: string, f: ExpandFilter, what: string) => void }) {
  const [a, setA] = useState<GraphAnswer<GNodeInfo> | null>(null);
  const id = graphId(n.key);
  useEffect(() => {
    setA(null);
    let live = true;
    loadNodeInfo(id).then((x) => live && setA(x));
    return () => { live = false; };
  }, [id]);
  if (!a) return <p className="note-line" role="status">Counting its links in the graph…</p>;
  if (a.state !== "ok") return null;
  const info = a.data;
  const avail = (info.available ?? []).filter((x) => x.count > 0);
  const canOpen = !!expandBy && !n.hub && info.node.expandable !== false && avail.length > 0;
  return (
    <div className="stack-sm">
      <Props rows={[
        ["Links in the graph", fmt(info.neighbourCount ?? avail.reduce((s, x) => s + x.count, 0))],
      ]} />
      {info.spellings && info.spellings.length > 0 && (
        <div className="stack-sm">
          <p className="h-small">Written differently in other records</p>
          <ul className="plain small">
            {info.spellings.map((s) => (
              <li key={`${s.where}|${s.text}`}>
                “{s.text}” <span className="muted">on {s.count > 1 ? `${fmt(s.count)} ${s.where.replace("entry", "entries").replace("account", "accounts")}` : s.where}{" "}
                ({s.records.map((r, i) => <span key={r}>{i ? ", " : ""}<span className="mono nowrap">{r}</span></span>)}{s.count > s.records.length ? ", …" : ""})</span>
                <br /><span className="note-line">Same taxpayer: {s.why}.</span>
              </li>
            ))}
          </ul>
        </div>
      )}
      {canOpen && (
        <details className="rel-expand">
          <summary>Expand by link type</summary>
          <ul className="plain small rel-expand-list">
            {avail.map((x) => {
              const what = `“${x.caption}” lines ${x.direction === "out" ? "from" : "into"} ${nodeName(n)}`;
              return (
                <li key={`${x.type}|${x.direction}`}>
                  <button type="button" className="linkish" onClick={() => expandBy!(n.key, { type: x.type, dir: x.direction }, what)}
                    aria-label={`Expand ${x.caption}, ${x.direction === "out" ? "outgoing" : "incoming"}, ${x.count}`}>
                    <span aria-hidden="true">{x.direction === "out" ? "→" : "←"}</span> {x.caption}
                  </button>{" "}<span className="muted">({fmt(x.count)})</span>
                </li>
              );
            })}
          </ul>
          <p className="note-line">Arrows: → from this dot, ← to it. Each opens up to 25 links.</p>
        </details>
      )}
    </div>
  );
}

export function StyleEditor({ k, styles, onChange, onClose, part }: {
  k: KindKey; styles: StyleRules; onChange: (s: StyleRules) => void; onClose: () => void; part: Part;
}) {
  const st = styleOf(styles, k);
  const set = (p: Partial<KindStyle>) => onChange({ ...styles, [k]: { ...st, ...p } });
  const counts = part.nodes.some((n) => kindKey(n) === k && n.count != null);
  return (
    <fieldset className="rel-style stack-sm">
      <legend className="h-small">How {kindWordOf(k).toLowerCase()} is drawn</legend>
      <div className="swatches" role="group" aria-label="Colour">
        {PALETTE.map((p, i) => (
          <button key={p.fill} type="button" className="swatch" style={{ background: p.fill, borderColor: p.border }} aria-pressed={st.color === i} aria-label={`Colour ${i + 1}`} onClick={() => set({ color: i })} />
        ))}
      </div>
      <div className="seg" role="group" aria-label="Size">
        {SIZE_STEPS.map((s) => <button key={s} type="button" aria-pressed={st.diameter === s} onClick={() => set({ diameter: s })}>{s}</button>)}
      </div>
      <label className="small">Caption{" "}
        <select value={st.caption} onChange={(e) => set({ caption: e.target.value as CaptionKey })}>
          <option value="name">Name</option>
          <option value="ref">Case reference</option>
          <option value="kind">Kind</option>
        </select>
      </label>
      {counts && (
        <label className="small"><input type="checkbox" checked={st.sizeByCount} onChange={(e) => set({ sizeByCount: e.target.checked })} /> Size by other taxpayers linked</label>
      )}
      <p className="small">
        <button type="button" className="linkish" onClick={() => { const next = { ...styles }; delete next[k]; onChange(next); }}>Reset</button>
        {" · "}<button type="button" className="linkish" onClick={onClose}>Done</button>
      </p>
    </fieldset>
  );
}

/* ---------- The selected item, in the inspector ---------- */

const SOURCE: Record<string, string> = {
  src_taxpayer: "Taxpayer register",
  src_registry_bank: "Bank account register",
  src_registry_role: "Company register (directors and owners)",
  src_payment: "Bank payment",
  src_invoice: "Invoice",
  src_return_line: "Tax return line",
  src_customs: "Customs declaration",
  src_declaration: "Customs declaration",
  "company-register": "Company register",
  "taxpayer-register": "Taxpayer register",
  "bank-registry": "Bank account register",
  "tax-returns": "Tax return",
};
/** "company-register:NV-T-041:FP-x" → "Company register NV-T-041 to FP-x". */
export function recordWords(id: string): string {
  const i = id.indexOf(":");
  if (i < 0) return id;
  const t = id.slice(0, i);
  return `${SOURCE[t] ?? "Record"} ${id.slice(i + 1).split(":").join(" to ")}`;
}

const isFirmRef = (r: string | null) => !!r && /^NV-T-[A-Za-z0-9_.:-]+$/.test(r);

function Props({ rows }: { rows: [string, ReactNode][] }) {
  return (
    <table className="rel-props">
      <tbody>{rows.map(([k, v]) => <tr key={k}><th scope="row">{k}</th><td>{v}</td></tr>)}</tbody>
    </table>
  );
}

export function SelDetail({ d, sel, onSelect, me, styles, actions }: {
  d: Drawing; sel: Sel; onSelect: (s: Sel) => void; me: string; styles: StyleRules;
  actions: { expand: (k: string) => void; hide: (keys: string[]) => void; canExpand: (k: string) => number; expandBy?: (k: string, f: ExpandFilter, what: string) => void;
    drawDealings?: (k: string, a: Dealings) => void;
    /** Door 1 (4zy): "How is this linked to <case firm>?" on any dot but the case's own; absent where there is no case. */
    route?: { to: string; ask: (k: string) => void; busy: boolean } };
}) {
  const byKey = new Map(d.nodes.map((n) => [n.key, n]));
  if (!sel) return null;
  if (sel.t === "many") {
    const ns = sel.nodes.map((k) => byKey.get(k)).filter((n): n is DrawNode => !!n);
    const es = sel.edges.map((k) => d.edges.find((e) => e.key === k)).filter((e): e is DrawEdge => !!e);
    const hideable = ns.filter((n) => !n.seed).map((n) => n.key);
    return (
      <section className="rel-detail stack-sm" aria-labelledby="rd-h" aria-live="polite">
        <h3 id="rd-h" className="h-small">{[ns.length && (ns.length === 1 ? "1 dot" : `${ns.length} dots`), es.length && (es.length === 1 ? "1 line" : `${es.length} lines`)].filter(Boolean).join(" and ")} selected</h3>
        {ns.length > 0 && <div className="chips">{ns.map((n) => <Chip key={n.key} sw={swatchOf(styles, kindKey(n))} icon={iconOf(kindKey(n))} onClick={() => onSelect({ t: "node", key: n.key })}>{nodeText(n)}</Chip>)}</div>}
        {es.length > 0 && (
          <ul className="plain small">{es.map((e) => <li key={e.key}><button type="button" className="linkish" onClick={() => onSelect({ t: "edge", key: e.key })}>{edgeWords(e, byKey)}</button></li>)}</ul>
        )}
        {hideable.length > 0 && <p className="small"><button type="button" className="btn" onClick={() => actions.hide(hideable)}>Hide {hideable.length === 1 ? "this dot" : `these ${hideable.length} dots`}</button></p>}
      </section>
    );
  }
  if (sel.t === "node") {
    const n = byKey.get(sel.key);
    if (!n) return null;
    const lines = d.edges.filter((e) => e.from === n.key || e.to === n.key);
    const hub = hubCount(n);
    const more = actions.canExpand(n.key);
    return (
      <section className="rel-detail stack-sm" aria-labelledby="rd-h" aria-live="polite">
        <Chip sw={swatchOf(styles, kindKey(n))} icon={iconOf(kindKey(n))}>{kindWordOf(kindKey(n))}</Chip>
        <h3 id="rd-h" className="h-small">
          {n.seed ? <>{nodeName(n)} ({n.asked ? "this case, the one asked" : "this case"})</> : n.kind === "firm" && isFirmRef(n.ref) && n.ref !== me
            ? <><a href={`#/case/${n.ref}`}>{nodeName(n)}</a>{n.label && <> · <span className="mono">{n.ref}</span></>}</>
            : nodeName(n)}
        </h3>
        <Props rows={[
          ...(n.ref ? [["Case reference", <span className="mono" key="r">{n.ref}</span>] as [string, ReactNode]] : []),
          ["Kind", n.seed ? "This case" : kindOfNode(n)],
          ...(n.country ? [["Country", n.country] as [string, ReactNode]] : []),
          ...(n.count != null ? [[n.kind === "account" ? "Other holders" : n.kind === "address" ? "Other firms registered here" : n.kind === "person" ? "Other firms directed" : "Other taxpayers linked", hub ?? String(n.count)] as [string, ReactNode]] : []),
          ...(n.group.length ? [["Group case", n.group.join(", ")] as [string, ReactNode]] : []),
          ["Lines", String(lines.length)],
        ]} />
        {actions.route && !n.seed && (n.hub
          ? <p className="small rel-route-ask"><button type="button" className="btn" aria-disabled="true" aria-describedby="rd-hubwhy">How is this linked to {actions.route.to}?</button> <span id="rd-hubwhy" className="muted">{nodeName(n)} is shared by {n.count ?? "many"} firms, so routes are not traced from it.</span></p>
          : <p className="small rel-route-ask"><button type="button" className="btn" disabled={actions.route.busy} onClick={() => actions.route!.ask(n.key)}>{actions.route.busy ? "Asking Relate…" : `How is this linked to ${actions.route.to}?`}</button></p>)}
        <p className="small">{nodeAbout(n, hub)}</p>
        {dealsWith(n) && <DealingsPanel n={n} me={me} drawn={(id) => d.nodes.some((m) => graphId(m.key) === id)}
          onDraw={actions.drawDealings ? (a) => actions.drawDealings!(n.key, a) : undefined} />}
        {opens(n) ? <NodeGraph n={n} expandBy={actions.expandBy} /> : !n.hub && !more && <p className="small">This dot {CLOSED}.</p>}
        {lines.length > 0 && (
          <ul className="plain small">
            {lines.map((e) => (
              <li key={e.key}>
                <button type="button" className="linkish" onClick={() => onSelect({ t: "edge", key: e.key })}>{e.label}</button>
                {(() => {
                  // Lines run from → to with a verb ("NV-T-042 → Pays → this case"); the arrow keeps the direction.
                  const o = byKey.get(e.from === n.key ? e.to : e.from);
                  const name = o ? (o.seed ? "this case" : nodeText(o)) : "?";
                  return e.from === n.key ? <> → {name}</> : <> ← {name}</>;
                })()}
                {" "}· {e.status === "possible" ? "a question, not a finding" : e.n === 1 ? "1 record" : `${e.n} records`}
              </li>
            ))}
          </ul>
        )}
        <p className="small rel-actions">
          {!n.hub && (opens(n) || more > 0) && <button type="button" className="btn" onClick={() => actions.expand(n.key)}>{more ? `Expand (${more} more)` : "Look for more links"}</button>}
          {!n.seed && <button type="button" className="btn" onClick={() => actions.hide([n.key])}>Hide</button>}
        </p>
      </section>
    );
  }
  const e = d.edges.find((x) => x.key === sel.key);
  if (!e) return null;
  const a = byKey.get(e.from), b = byKey.get(e.to);
  const q = e.question;
  return (
    <section className={`rel-detail stack-sm${e.status === "possible" ? " possible" : ""}`} aria-labelledby="rd-h" aria-live="polite">
      <Chip>{e.label}</Chip>
      <h3 id="rd-h" className="h-small">{a ? nodeText(a) : "?"} → {b ? nodeText(b) : "?"}</h3>
      <Props rows={[
        ["Link", e.label],
        ["From", a ? nodeText(a) : "?"],
        ["To", b ? nodeText(b) : "?"],
        ["Shown by", e.status === "possible" ? "A possible link: a question, not a finding" : e.n === 1 ? "1 record" : `${e.n} records`],
        ...(whenText(e) ? [["When", whenText(e)] as [string, ReactNode]]
          : undated(e) ? [["When", <><span className="rel-nodate">no date</span> Always shows on the time strip</>] as [string, ReactNode]] : []),
      ]} />
      <p className="small">
        {e.status === "possible"
          ? <>{a ? nodeText(a) : "?"} and {b ? nodeText(b) : "?"} may be linked. A model suggested it and no record shows it, so it is a question to ask, not a finding, and never goes in a letter.</>
          : <>{a ? nodeText(a) : "?"} → {e.label.charAt(0).toLowerCase() + e.label.slice(1)} → {b ? nodeText(b) : "?"}. </>}
        {e.status === "possible" ? null : e.n === 1 ? "One record shows it." : `${e.n} records show it.`}
      </p>
      {e.records.length > 0 && (
        <>
          <p className="note-line">The records behind it</p>
          <ul className="plain small mono-list">{e.records.map((r) => <li key={r}>{recordWords(r)}</li>)}</ul>
        </>
      )}
      {q && (
        <>
          <p className="small"><strong>What the records show:</strong> {(q.recordReasons ?? []).join("; ") || "nothing yet"}.</p>
          <p className="small"><strong>Rule out first:</strong> a lawful reason for the likeness (for example the same office park, accountant or family) closes it.</p>
          <p className="note-line">
            {q.statusLabel} · suggested by the {q.model}
            {q.askedOf ? <> · {q.askedOf === me ? "this firm is the one asked" : <>{q.askedOf} is the one asked</>}</> : null}
          </p>
        </>
      )}
    </section>
  );
}

/** A line's time in words, from the graph API's date fields: "On 2025-03-14", "2024-01-05 to 2025-02-28",
 * "From 2018-01-01, still holds", or "" when it has none. */
export function whenText(e: DrawEdge): string {
  if (e.dateKind === "event") {
    if (e.date) return `On ${e.date}`;
    if (e.dates?.first) return e.dates.first === e.dates.last || !e.dates.last ? `On ${e.dates.first}` : `${e.dates.first} to ${e.dates.last}`;
  }
  if (e.dateKind === "period" && e.dates?.first) return `${e.dates.first} to ${e.dates.last ?? "…"}`;
  if (e.dateKind === "state" && (e.validFrom || e.validTo)) return e.validTo ? `${e.validFrom ?? "…"} to ${e.validTo}` : `From ${e.validFrom}, still holds`;
  return "";
}

/** What a count of 0 means for a shared thing, in register terms only: payments into an account do not share it
 * ("Who else does it deal with?" lists those). */
const ALONE: Partial<Record<DrawNode["kind"], string>> = {
  account: " (no other holder)", address: " (no other firm registered here)", person: " (directs no other firm)",
};

function nodeAbout(n: DrawNode, hub: string | null): string {
  const where = n.country && n.country !== "LS" ? ` (${n.country})` : "";
  if (n.seed) return "The firm this case is about.";
  if (hub) return `${kindOfNode(n)}${where} shared by ${hub}. Shared by so many that on its own it says little, so it is counted, not opened.`;
  const group = n.group.length ? ` It is in this firm's group case (${n.group.join(", ")}).` : "";
  if (n.kind === "firm") return `Another firm.${group}`;
  const others = n.count == null ? "" : n.count === 0 ? (ALONE[n.kind] ? `, ${ALONE[n.kind]!.slice(2, -1)}` : "") : n.count === 1 ? ", also linked to 1 other taxpayer" : `, also linked to ${n.count} other taxpayers`;
  return `${kindOfNode(n)}${where}${others}.${group}`;
}

/* ---------- The same links as a plain table (The Relationship View Rule 6; research 73 §12–13) ---------- */

/** Lines in the keyboard's order: by the far end's place in table order (this case's own lines first), then the near
 * end, then the words. The drawing, the listbox and the table all read in this one order. */
export function lineOrder(nodes: DrawNode[], edges: DrawEdge[], seed: string): DrawEdge[] {
  const at = new Map(nodes.map((n, i) => [n.key, i]));
  const far = (e: DrawEdge) => {
    const a = at.get(e.from) ?? 1e9, b = at.get(e.to) ?? 1e9;
    return e.from === seed ? [b, a] : e.to === seed ? [a, b] : [Math.max(a, b), Math.min(a, b)];
  };
  return [...edges].sort((x, y) => {
    const [fx, nx] = far(x), [fy, ny] = far(y);
    return fx - fy || nx - ny || x.label.localeCompare(y.label) || x.key.localeCompare(y.key);
  });
}

const touches = (e: DrawEdge, sel: Sel) => {
  if (!sel) return false;
  if (sel.t === "edge") return sel.key === e.key;
  if (sel.t === "node") return e.from === sel.key || e.to === sel.key;
  return sel.edges.includes(e.key) || sel.nodes.includes(e.from) || sel.nodes.includes(e.to);
};

/** One row per line: From → Link → To · what shows it. `interactive` false = the screen-reader copy kept beside the
 * drawing (no buttons, so no focus can land on something unseen). */
export function RelTable(props: { d: Drawing; part: Part; sel: Sel; onSelect: (s: Sel) => void; interactive: boolean; proof?: ReadonlySet<string> }) {
  // The hidden copy shows no selection, so it need not re-render when the selection changes (research 87).
  return PERF.react && !props.interactive ? <HiddenTable d={props.d} part={props.part} proof={props.proof} /> : <RelTableBody {...props} />;
}
const noSelect = () => {};
const HiddenTable = memo(function HiddenTable({ d, part, proof }: { d: Drawing; part: Part; proof?: ReadonlySet<string> }) {
  return <RelTableBody d={d} part={part} sel={null} onSelect={noSelect} interactive={false} proof={proof} />;
});

function RelTableBody({ d, part, sel, onSelect, interactive, proof }: {
  d: Drawing; part: Part; sel: Sel; onSelect: (s: Sel) => void; interactive: boolean; proof?: ReadonlySet<string>;
}) {
  const { nodes, edges } = part;
  const byKey = useMemo(() => new Map(nodes.map((n) => [n.key, n])), [nodes]);
  const all = useMemo(() => {
    const o = lineOrder(nodes, edges, d.seed);
    return proof ? caseTableOrder(o, proof) : o;
  }, [nodes, edges, d.seed, proof]);
  // Case pages: at most TABLE_CAP rows until "Show all N links" (4zq); a pick in the drawing of a row past the cap opens them all.
  const [showAll, setShowAll] = useState(false);
  const short = !!proof && interactive && all.length > TABLE_CAP;
  const hiddenPick = short && !showAll && all.slice(TABLE_CAP).some((e) => touches(e, sel)) && !all.slice(0, TABLE_CAP).some((e) => touches(e, sel));
  useEffect(() => { if (hiddenPick) setShowAll(true); }, [hiddenPick]);
  const wrap = useRef<HTMLDivElement>(null);
  // Bring the first picked row into the table's own view (never the page: the drawing stays where the officer is).
  useEffect(() => {
    const w = wrap.current;
    const row = w?.querySelector<HTMLElement>("tr.is-sel");
    if (!w || !row || w.scrollHeight <= w.clientHeight) return;
    w.scrollTop = Math.max(0, row.offsetTop - 40);
  }, [sel, showAll]);
  // The hidden copy of a big drawing is capped; the caption says so, and "Show as a table" has every row.
  const capped = PERF.react && !interactive && all.length > SR_ROWS;
  const rows = capped ? all.slice(0, SR_ROWS) : short && !showAll ? all.slice(0, TABLE_CAP) : all;
  const possible = all.filter((e) => e.status === "possible").length;
  const name = (k: string) => {
    const n = byKey.get(k);
    if (!n) return "?";
    if (n.seed) return d.members?.length ? nodeText(n) : "This case";
    const about = n.kind === "firm" ? "" : n.hub ? "" : n.count === 0 ? ALONE[n.kind] ?? "" : "";
    return `${nodeText(n)}${about}`;
  };
  const end = (k: string) => {
    const n = byKey.get(k);
    if (!interactive || !n || n.seed) return name(k);
    const on = sel?.t === "node" && sel.key === k;
    return <button type="button" className="linkish" aria-pressed={on} onClick={() => onSelect(on ? null : { t: "node", key: k })}>{name(k)}</button>;
  };
  const caption = `The same links as a table: ${nodes.length - 1 === 1 ? "1 party" : `${nodes.length - 1} parties`}, ${all.length === 1 ? "1 line" : `${all.length} lines`}${possible ? `, ${possible === 1 ? "1 possible link" : `${possible} possible links`}` : ""}.`;
  return (
    <>
    <div ref={wrap} className={interactive ? "table-wrap rel-table" : "sr-only"}>
      <table role="table">
        <caption>{caption}{proof && all.some((e) => e.records.some((r) => proof.has(r))) ? " The links the checks used come first." : ""}{interactive ? " Pick a link or a name to see why it is here." : ""}{capped ? ` Showing the first ${SR_ROWS} of ${all.length.toLocaleString("en-GB")} lines. Show as a table lists them all.` : ""}</caption>
        <thead role="rowgroup">
          <tr role="row">
            <th scope="col" role="columnheader">From</th>
            <th scope="col" role="columnheader">Link</th>
            <th scope="col" role="columnheader">To</th>
            <th scope="col" role="columnheader">Shown by</th>
          </tr>
        </thead>
        <tbody role="rowgroup">
          {rows.map((e) => {
            const on = sel?.t === "edge" && sel.key === e.key;
            return (
              <tr key={e.key} role="row" className={`${touches(e, sel) ? "is-sel" : ""}${e.status === "possible" ? " possible" : ""}`.trim() || undefined}>
                <td role="cell" data-label="From">{end(e.from)}</td>
                <td role="cell" data-label="Link">
                  {interactive
                    ? <button type="button" className="linkish" aria-pressed={on} onClick={() => onSelect(on ? null : { t: "edge", key: e.key })}>{e.label}</button>
                    : e.label}
                </td>
                <td role="cell" data-label="To">{end(e.to)}</td>
                <td role="cell" data-label="Shown by" className="nowrap">
                  {e.status === "possible"
                    ? <span className="badge outline">Possible: ask</span>
                    : e.n === 1 ? "1 record" : `${e.n} records`}
                  {undated(e) && <> <span className="rel-nodate">no date</span></>}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
    {short && (
      <div className="row rel-table-more">
        <span className="note-line">Showing {rows.length} of {all.length} links.</span>
        <button type="button" className="btn ghost" aria-expanded={showAll} onClick={() => setShowAll((x) => !x)}>
          {showAll ? "Show fewer" : `Show all ${all.length} links`}
        </button>
      </div>
    )}
    </>
  );
}
