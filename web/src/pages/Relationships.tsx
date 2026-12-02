import { useEffect, useId, useMemo, useRef, useState, type KeyboardEvent } from "react";
import {
  createView, deleteView, listViews, loadCase, loadDrawing, loadNodeInfo, loadRelationships, openView,
  type CaseRelationships, type DrawEdge, type DrawNode, type Drawing, type ExpandFilter, type GNode, type GraphAnswer,
  type CypherAnswer, type RelGroup, type RelQuestion, type SavedView, type ViewSummary,
} from "../data";
import { Term } from "../components";
import { GraphPanel, Overview, RelDrawing, RelTable, SelDetail, StyleEditor, loadStyles, nodeText, saveStyles, selNodes, visiblePart, withoutTypes, type Placement, type Sel, type TypeSwitches } from "./RelDrawing";
import { PALETTE, PHONE_MEDIA, type KindKey, type KindStyle, type StyleRules } from "../graphStyle";
import type { LayoutMode, NeoGraphView } from "../graphView";
import { CLOSED, expandNode, fromCypher, graphId, keyOfId, localNeighbours, opens, toDrawNode } from "../graphSource";
import { queryForExpand, queryForPath, queryForPick } from "../cypherTeach";
import { exportKey, lastingKey, outsideAt, PATH_MAX, shortestPath, timeline } from "../graphTools";
import { nodeName } from "../relLayout";
import { GraphSearch } from "./GraphSearch";
import { CypherTable, GraphCypher, type CypherHow } from "./GraphCypher";
import { ExportPanel, TimeStrip, ViewsPanel } from "./GraphTools";

/* The Relationships panel (DESIGN.md: The Relationship View Rule, The Question Rule). One plain sentence, and possible
 * links folded into "questions to ask". A fired R-check is a card in "Checks that fired". The drawing goes here. A
 * possible link is a question, never a finding. */

const FIRM = /^NV-T-[A-Za-z0-9_.:-]+$/;

function andList(xs: string[]): string {
  return xs.length <= 1 ? xs.join("") : `${xs.slice(0, -1).join(", ")} and ${xs[xs.length - 1]}`;
}

function others(g: RelGroup, me: string): string[] {
  return g.members.filter((m) => m.id !== me).map((m) => m.id ?? "a firm without a case reference");
}

/** Rule 1: one plain sentence first. Built from what the engine decided, never from a model's reasons. */
export function relSentence(r: CaseRelationships): string {
  const parts: string[] = [];
  if (r.groups.length) {
    const each = r.groups.map((g) => {
      const o = others(g, r.ref);
      const names = andList(g.checks.map((c) => c.name.charAt(0).toLowerCase() + c.name.slice(1)));
      return o.length ? `with ${andList(o)} (${names})` : `on its own records (${names})`;
    });
    parts.push(
      r.groups.length === 1
        ? `The relationship checks put this firm in one group case, ${each[0]}.`
        : `The relationship checks put this firm in ${r.groups.length} group cases: ${andList(each)}.`,
    );
  }
  if (r.questions.length)
    parts.push(
      r.questions.length === 1
        ? `One possible link with ${r.questions[0].other ?? "another firm"} is a question to ask, not a finding.`
        : `${r.questions.length} possible links are questions to ask, not findings.`,
    );
  if (parts.length) return parts.join(" ");
  const missing = missingSources(r);
  if (missing.length) return "No relationship check can run on the records held yet.";
  return "No relationship check found a link for this firm, and no possible link names it.";
}

function missingSources(r: CaseRelationships): string[] {
  const seen = new Map<string, string>();
  for (const g of r.dataGaps) for (const n of g.needs) if (!n.held && !seen.has(n.source)) seen.set(n.source, n.label);
  return [...seen.values()];
}

export function RelationshipsPanel({ refId }: { refId: string }) {
  const [a, setA] = useState<GraphAnswer<CaseRelationships> | null>(null);
  useEffect(() => {
    setA(null);
    let live = true;
    loadRelationships(refId).then((x) => live && setA(x));
    return () => { live = false; };
  }, [refId]);

  return (
    <section className="card stack-sm" aria-labelledby="rel-h" aria-busy={a === null}>
      <h2 id="rel-h">Relationships</h2>
      {a === null ? (
        <p className="muted" role="status">Reading the relationship checks…</p>
      ) : a.state === "off" ? (
        <p className="muted">The relationship checks are not connected on this machine. Nothing on this case depends on them.</p>
      ) : a.state === "absent" ? (
        <p className="muted">This firm is not in the relationship results.</p>
      ) : a.state === "error" ? (
        <p className="muted">The relationship checks did not answer for this case ({a.message}).</p>
      ) : (
        <RelBody r={a.data} />
      )}
    </section>
  );
}

function RelBody({ r }: { r: CaseRelationships }) {
  const [d, setD] = useState<GraphAnswer<Drawing> | null>(null);
  useEffect(() => {
    setD(null);
    let live = true;
    loadDrawing(r.ref).then((x) => live && setD(x));
    return () => { live = false; };
  }, [r.ref]);
  const drawn = d?.state === "ok" && d.data.nodes.length > 1;
  const questions = [...r.questions].sort((x, y) => x.id.localeCompare(y.id));   // a fixed order, never by rank (Graph Interaction Rule 6)
  return (
    <>
      <p className="band-main">{relSentence(r)}</p>
      {d === null ? (
        <p className="muted small" role="status">Drawing this firm's links…</p>
      ) : drawn ? (
        <DrawingBlock d={(d as { data: Drawing }).data} />
      ) : d.state === "ok" ? (
        <p className="muted small">The records hold no shared bank account, address, director or trading partner for this firm yet, so there is nothing to draw.</p>
      ) : (
        questions.length > 0 && (
          // Without the drawing, the possible links still reach the officer as questions (#222).
          <details>
            <summary>{questions.length === 1 ? "1 question to ask" : `${questions.length} questions to ask`}</summary>
            <div className="stack-sm" style={{ marginTop: 8 }}>
              {questions.map((q) => <QuestionBlock key={q.id} q={q} me={r.ref} />)}
            </div>
          </details>
        )
      )}
    </>
  );
}

const PHONE = PHONE_MEDIA;

/** keys: added to `extra` (or hidden); nodes: drawn from the API (default: keys); edges: lines from the API; unhid:
 * hidden dots a search pick showed again. */
type Undo = {
  kind: "expand" | "hide" | "pick" | "types" | "cypher" | "cypher-replace"; keys: string[]; nodes?: string[]; edges?: string[]; unhid?: string[]; off?: string[];
  /** cypher-replace: the whole drawing before the query replaced it. */
  before?: Before;
};
type Before = { qbase: Drawing | null; added: { nodes: DrawNode[]; edges: DrawEdge[] }; extra: string[]; hidden: string[]; off: string[]; upTo: number; replay: Replay[]; qtable: CypherAnswer | null };
/** How the drawing grew, kept in a saved view's `seed` so opening it asks the graph again (research 86 §3 V1, V4):
 * an expand of a dot (its lasting key, with the menu's filter) or a search pick (the graph id). */
type Replay = { e: string; f?: ExpandFilter } | { p: string };

/** A saved view's style rules: each kind's palette colour by name (#hex, the server checks it) and its index. */
function styleRules(s: StyleRules) {
  return { rules: Object.entries(s).filter((x): x is [string, KindStyle] => !!x[1]).map(([kind, st]) => ({ kind, colour: PALETTE[st.color]?.fill ?? PALETTE[0].fill, ...st })) };
}
function stylesOf(v: SavedView): StyleRules {
  const out: StyleRules = {};
  for (const r of (v.style?.rules ?? []) as Record<string, unknown>[]) {
    if (typeof r.kind !== "string" || typeof r.color !== "number" || !PALETTE[r.color]) continue;
    out[r.kind] = { color: r.color, diameter: Number(r.diameter) || 65, caption: (r.caption as KindStyle["caption"]) ?? "name", sizeByCount: !!r.sizeByCount };
  }
  return out;
}

/** Toolbar → drawing beside its inspector (desktop; phones: the table first, "Show drawing") → "Show more" (one source
 * family a step). Selection is one state, so a row and a dot stay in step both ways. Expand (double-click) and Hide are
 * undoable (P14, P16). Screen readers always get the table: when it is not on screen it is kept as a visually hidden
 * copy. */
/** The graph page (#/graph): one firm's drawing to start from, with search and the Cypher box on top. Every dot, line and
 * query answer comes from the Relate store through the server's read-only connection. */
export function GraphExplorer({ seed, finding }: { seed: string; finding?: { caseRef: string; check: string } | null }) {
  const [d, setD] = useState<GraphAnswer<Drawing> | null>(null);
  // From a case page's "Run it in the Cypher box": the finding's own query, put in the box (not run).
  const [fill0, setFill0] = useState<{ text: string; words: string } | null>(null);
  const fCase = finding?.caseRef, fCheck = finding?.check;
  useEffect(() => {
    setD(null);
    let live = true;
    loadDrawing(seed).then((x) => live && setD(x));
    return () => { live = false; };
  }, [seed]);
  useEffect(() => {
    setFill0(null);
    if (!fCase || !fCheck) return;
    let live = true;
    loadCase(fCase).then((c) => {
      const h = c.hits.find((x) => x.id === fCheck);
      if (live) setFill0(h?.cypher ? { text: h.cypher.run, words: `${fCheck} on ${fCase.split("+").join(" + ")}: the check's own query from ${h.cypher.file}, narrowed to this finding. Press Run or Ctrl+Enter to run it on Relate.` } : null);
    }).catch(() => live && setFill0(null));
    return () => { live = false; };
  }, [fCase, fCheck]);
  if (d === null) return <p className="muted" role="status">Reading the graph from Relate…</p>;
  if (d.state !== "ok") return <p className="muted">The graph did not answer ({d.state === "error" ? d.message : d.state}). Is <code>python server.py</code> running?</p>;
  return <DrawingBlock d={d.data} cypher startWith="cypher" fill0={fill0} />;
}

function DrawingBlock({ d: caseBase, cypher = false, startWith = "search", fill0 = null }: {
  d: Drawing; cypher?: boolean; startWith?: "search" | "cypher";
  /** Text to put in the Cypher box when the page opens (a finding's query from the case page). */
  fill0?: { text: string; words: string } | null;
}) {
  // cypher: the graph page's Cypher box (read-only). The case page never passes it.
  const withCypher = cypher && caseBase.mode === "demo";
  const [ask, setAsk] = useState<"search" | "cypher">(startWith);
  // A query that replaced the drawing becomes its base; Undo (or "Back to …") brings the case's drawing back.
  const [qbase, setQbase] = useState<Drawing | null>(null);
  const [qtable, setQtable] = useState<CypherAnswer | null>(null);
  // "Show the query": the read query behind the last click (search pick, expand, Expand by, a source's Show, a path).
  const [behind, setBehind] = useState<{ text: string; what: string } | null>(null);
  const [fillQ, setFillQ] = useState<{ text: string; words: string; n: number } | null>(null);
  useEffect(() => {
    if (!fill0) return;
    setAsk("cypher");
    setFillQ((f) => ({ ...fill0, n: (f?.n ?? 0) + 1 }));
  }, [fill0]);
  const showQuery = () => {
    if (!behind) return;
    setAsk("cypher");
    setFillQ((f) => ({ text: behind.text, words: `This query gives the same dots as ${behind.what}. Press Run or Ctrl+Enter to try it.`, n: (f?.n ?? 0) + 1 }));
  };
  const base = qbase ?? caseBase;
  // Nodes and lines the graph API added on expand, merged into the case's answer (graphSource.ts).
  const [added, setAdded] = useState<{ nodes: DrawNode[]; edges: DrawEdge[] }>({ nodes: [], edges: [] });
  const d = useMemo<Drawing>(() => (added.nodes.length || added.edges.length
    ? { ...base, nodes: [...base.nodes, ...added.nodes], edges: [...base.edges, ...added.edges] } : base), [base, added]);
  const [upTo, setUpTo] = useState(0);
  const [sel, setSel] = useState<Sel>(null);
  const [extra, setExtra] = useState<string[]>([]);
  const [hidden, setHidden] = useState<string[]>([]);
  const [undo, setUndo] = useState<Undo[]>([]);
  const [grewFrom, setGrewFrom] = useState<string | null>(null);
  const [mode, setMode] = useState<LayoutMode>("force");
  const [styles, setStyles] = useState<StyleRules>(loadStyles);
  const [editing, setEditing] = useState<KindKey | null>(null);
  const [note, setNote] = useState("");
  const loneId = useId();
  const [phone, setPhone] = useState(() => typeof matchMedia === "function" && matchMedia(PHONE).matches);
  // The table of the drawing's links under it, open by default (owner, 1 Dec): drawing first, then the table, on every width.
  const [tableOpen, setTableOpen] = useState(true);
  const [off, setOff] = useState<string[]>([]);   // link types switched off in the side panel (step 15)
  // Step 11 (research 86): the time strip, saved views, export and shortest path.
  const [replay, setReplay] = useState<Replay[]>([]);
  const [panel, setPanel] = useState<"views" | "export" | null>(null);
  const [timeOpen, setTimeOpen] = useState(false);
  const [at, setAt] = useState(-1);                // index into the timeline's months; -1 = the last
  const [views, setViews] = useState<ViewSummary[] | "off" | null>(null);
  const [busy, setBusy] = useState(false);
  const [place, setPlace] = useState<Placement | null>(null);
  const engine = useRef<NeoGraphView | null>(null);
  useEffect(() => {
    let live = true;
    listViews().then((a) => live && setViews(a.state === "ok" ? a.data.views : "off"));
    return () => { live = false; };
  }, []);
  useEffect(() => {
    if (typeof matchMedia !== "function") return;
    const m = matchMedia(PHONE);
    const f = () => setPhone(m.matches);
    m.addEventListener("change", f);
    return () => m.removeEventListener("change", f);
  }, []);
  useEffect(() => { setUpTo(0); setSel(null); setExtra([]); setHidden([]); setUndo([]); setGrewFrom(null); setAdded({ nodes: [], edges: [] }); setReplay([]); setTimeOpen(false); setAt(-1); }, [base]);
  useEffect(() => { setOff([]); }, [base]);
  useEffect(() => { setQbase(null); setQtable(null); }, [caseBase]);
  const extraSet = useMemo(() => new Set(extra), [extra]);
  const hiddenSet = useMemo(() => new Set(hidden), [hidden]);
  const full = useMemo(() => visiblePart(d, upTo, extraSet, hiddenSet), [d, upTo, extraSet, hiddenSet]);
  const offSet = useMemo(() => new Set(off), [off]);
  const part = useMemo(() => withoutTypes(full, offSet), [full, offSet]);
  // Every link type in the drawing with its line count, switched on or not (counted before the filter).
  const types = useMemo(() => {
    const m = new Map<string, number>();
    for (const e of full.edges) m.set(e.label, (m.get(e.label) ?? 0) + 1);
    return [...m.entries()].sort((x, y) => x[0].localeCompare(y[0]));
  }, [full]);
  const setTypes = (next: string[], words: string) => {
    setUndo((u) => [...u, { kind: "types", keys: [], off }]);
    setOff(next);
    setSel(null);
    setGrewFrom(null);
    setNote(words);
  };
  const switches: TypeSwitches = { types, off: offSet, set: setTypes };
  const { nodes, edges } = part;
  const shown = useMemo(() => new Set(nodes.map((n) => n.key)), [nodes]);
  const byKey = useMemo(() => new Map(d.nodes.map((n) => [n.key, n])), [d]);

  /** The neighbours a double-click would add: linked in the whole answer, not on screen; never through a hub. */
  const expandable = (k: string) => localNeighbours(d, k, shown).length;
  const expand = (k: string) => expandWith(k);
  /** Expand a dot; with a filter, only one link type and direction, or one family (the inspector's menu). */
  const expandWith = async (k: string, filter?: ExpandFilter, what?: string) => {
    const n = byKey.get(k);
    const name = n ? nodeText(n) : "this dot";
    // A dot the API does not open: no request, no 404; the status line says why.
    if (n && !n.hub && !opens(n) && (filter || !localNeighbours(d, k, shown).length)) { setNote(`${name} ${CLOSED}.`); return; }
    setNote(`Looking for ${what ?? `more links around ${name}`}…`);
    const x = await expandNode(d, k, shown, filter);
    const newNodes = x.nodes.map((m) => m.key);
    const add = [...x.keys, ...newNodes];
    if (!add.length && !x.edges.length) { setNote(`Nothing added${what ? ` for ${what}` : ` around ${name}`}: ${x.why ?? "nothing more is linked to it"}.`); return; }
    if (x.nodes.length || x.edges.length) setAdded((a) => ({ nodes: [...a.nodes, ...x.nodes], edges: [...a.edges, ...x.edges] }));
    setHidden((h) => h.filter((y) => !add.includes(y)));
    setExtra((y) => [...y, ...add]);
    setUndo((u) => [...u, { kind: "expand", keys: add, edges: x.edges.map((e) => e.key) }]);
    const lk = lastingKey(k, d.mode);
    setReplay((r) => [...r, lk ? (filter ? { e: lk, f: filter } : { e: lk }) : { e: "" }]);
    setGrewFrom(k);
    const of = x.source === "api" && x.total > x.shown ? ` (showing ${x.shown} of ${x.total}${x.capped ? "+" : ""} links)` : "";
    const filtered = off.length ? " Link types switched off stay hidden." : "";
    setNote(`${add.length === 1 ? "1 dot" : `${add.length} dots`} added${what ? ` for ${what}` : ` around ${name}`}${of}.${filtered}`);
    setBehind({ text: queryForExpand(graphId(k), filter), what: what ? `the ${what}` : filter?.type ? `the ${filter.type} links of ${name}` : `opening ${name}` });
  };
  /** A search pick: put the node in the scene (once, merged by id) and select it. Undoable like an expand. */
  const pick = (g: GNode) => {
    const have = keyOfId(d, g.id);
    const k = have ?? `g:${g.id}`;
    const name = g.caption || g.id;
    if (have && shown.has(have)) { setSel({ t: "node", key: have }); setNote(`${name} is already in the drawing: selected.`); return; }
    if (!have) setAdded((a) => ({ ...a, nodes: [...a.nodes, toDrawNode(g)] }));
    const unhid = hidden.includes(k) ? [k] : [];
    if (unhid.length) setHidden((h) => h.filter((y) => y !== k));
    const fresh = extra.includes(k) ? [] : [k];
    setExtra((y) => [...y, ...fresh]);
    setUndo((u) => [...u, { kind: "pick", keys: fresh, nodes: have ? [] : [k], edges: [], unhid }]);
    setReplay((r) => [...r, { p: g.id }]);
    setGrewFrom(null);
    setSel({ t: "node", key: k });
    setNote(`${name} added to the drawing and selected.${opens(toDrawNode(g)) ? " Double-click it to expand." : ""}`);
    setBehind({ text: queryForPick(g.id), what: `the search pick ${name}` });
  };
  const hide = (keys: string[]) => {
    const ks = keys.filter((k) => shown.has(k) && !byKey.get(k)?.seed);
    if (!ks.length) return;
    setHidden((h) => [...h, ...ks]);
    setUndo((u) => [...u, { kind: "hide", keys: ks }]);
    setSel(null);
    setGrewFrom(null);
    setNote(`${ks.length === 1 ? "1 dot" : `${ks.length} dots`} hidden.`);
  };
  const lone = useMemo(() => {
    const linked = new Set<string>();
    for (const e of edges) { linked.add(e.from); linked.add(e.to); }
    return nodes.filter((n) => !n.seed && !linked.has(n.key)).map((n) => n.key);
  }, [nodes, edges]);
  const undoLast = () => {
    const last = undo[undo.length - 1];
    if (!last) return;
    setUndo((u) => u.slice(0, -1));
    setGrewFrom(null);
    if (last.kind === "types") setOff(last.off ?? []);
    else if (last.kind === "cypher-replace" && last.before) restore(last.before);
    else if (last.kind !== "hide") {
      setReplay((r) => r.slice(0, -1));
      setExtra((x) => x.filter((k) => !last.keys.includes(k)));
      if (last.unhid?.length) setHidden((h) => [...h, ...last.unhid!]);
      const gone = new Set([...(last.nodes ?? last.keys), ...(last.edges ?? [])]);
      setAdded((a) => ({ nodes: a.nodes.filter((m) => !gone.has(m.key)), edges: a.edges.filter((e) => !gone.has(e.key)) }));
    }
    else setHidden((h) => h.filter((k) => !last.keys.includes(k)));
    setNote(last.kind === "expand" ? "Expand undone." : last.kind === "pick" ? "Search pick undone." : last.kind === "types" ? "Link-type change undone."
      : last.kind === "cypher" ? "Query result taken out of the drawing." : last.kind === "cypher-replace" ? "The drawing before the query is back." : "Hide undone.");
  };

  /* ---------- The Cypher box (graph page, demo only): its answer into the same drawing and table ---------- */
  const snapshot = (): Before => ({ qbase, added, extra, hidden, off, upTo, replay, qtable });
  const restore = (b: Before) => {
    setQbase(b.qbase); setAdded(b.added); setExtra(b.extra); setHidden(b.hidden); setOff(b.off); setUpTo(b.upTo); setReplay(b.replay); setQtable(b.qtable);
    setSel(null);
  };
  const backToCase = () => {
    setUndo((u) => [...u, { kind: "cypher-replace", keys: [], before: snapshot() }]);
    restore({ qbase: null, added: { nodes: [], edges: [] }, extra: [], hidden: [], off: [], upTo: 0, replay: [], qtable: null });
    setGrewFrom(null);
    setNote(`Back to the drawing of ${caseBase.ref}. Undo brings the query result back.`);
  };
  const onCypher = (a: CypherAnswer, how: CypherHow): string => {
    const rows = a.shown === 1 ? "1 row" : `${a.shown} rows`;
    const tail = [...a.notes].join(" ");
    setQtable(a.table && a.rows.length ? a : null);
    const inTable = a.table && a.rows.length ? " The values are in the query table under the drawing." : "";
    if (!a.graph) {
      const words = a.shown ? `${rows}, nothing to draw.${inTable}${tail ? ` ${tail}` : ""}` : "No rows: nothing matched.";
      setNote(words);
      return words;
    }
    setGrewFrom(null);
    setSel(null);
    if (how === "replace") {
      const x = fromCypher(a.nodes, a.relationships);
      setUndo((u) => [...u, { kind: "cypher-replace", keys: [], before: snapshot() }]);
      setQbase({ ...caseBase, nodes: x.nodes, edges: x.edges, steps: [], total: x.edges.length, capped: false });
      setAdded({ nodes: [], edges: [] }); setExtra([]); setHidden([]); setOff([]); setUpTo(0); setReplay([]);
      const words = `${rows}: ${x.nodes.length === 1 ? "1 dot" : `${x.nodes.length} dots`} and ${x.edges.length === 1 ? "1 line" : `${x.edges.length} lines`} drawn in place of the drawing.${inTable}${tail ? ` ${tail}` : ""} Undo brings the drawing before back.`;
      setNote(words);
      return words;
    }
    const x = fromCypher(a.nodes, a.relationships, d);
    const fresh = x.nodes.map((n) => n.key);
    const show = [...new Set([...fresh, ...x.keys.filter((k) => !shown.has(k)), ...x.edges.flatMap((e) => [e.from, e.to]).filter((k) => !shown.has(k))])];
    const unhid = hidden.filter((k) => show.includes(k));
    setAdded((p) => ({ nodes: [...p.nodes, ...x.nodes], edges: [...p.edges, ...x.edges] }));
    if (unhid.length) setHidden((h) => h.filter((k) => !unhid.includes(k)));
    const ext = show.filter((k) => !extra.includes(k));
    setExtra((y) => [...y, ...ext]);
    setReplay((r) => [...r, { e: "" }]);
    setUndo((u) => [...u, { kind: "cypher", keys: ext, nodes: fresh, edges: x.edges.map((e) => e.key), unhid }]);
    const words = `${rows}: ${show.length === 1 ? "1 dot" : `${show.length} dots`} and ${x.edges.length === 1 ? "1 line" : `${x.edges.length} lines`} added to the drawing${show.length || x.edges.length ? "" : " (all already drawn)"}.${inTable}${tail ? ` ${tail}` : ""}`;
    setNote(words);
    return words;
  };
  const onKey = (ev: KeyboardEvent<HTMLDivElement>) => {
    const mod = ev.metaKey || ev.ctrlKey, key = ev.key.toLowerCase();
    const inDrawing = (ev.target as HTMLElement).classList.contains("rel-drawing");
    // Bloom's scene shortcuts while the drawing has focus (research 86 §8): hide, hide others, invert, inspect.
    if (mod && inDrawing && key === "h") {
      const keep = new Set([...selNodes(sel), ...nodes.filter((n) => n.seed).map((n) => n.key)]);
      hide(ev.shiftKey ? nodes.filter((n) => !keep.has(n.key)).map((n) => n.key) : selNodes(sel));
      ev.preventDefault();
    } else if (mod && ev.altKey && inDrawing && key === "a") {
      const on = new Set(selNodes(sel));
      const rest = nodes.filter((n) => !on.has(n.key)).map((n) => n.key);
      setSel(rest.length === 1 ? { t: "node", key: rest[0] } : rest.length ? { t: "many", nodes: rest, edges: [] } : null);
      ev.preventDefault();
    } else if (mod && inDrawing && key === "i") {
      (document.querySelector(".rel-inspector") as HTMLElement | null)?.focus();
      ev.preventDefault();
    } else if (mod && key === "z") { undoLast(); ev.preventDefault(); }
    else if ((ev.key === "Delete" || ev.key === "Backspace") && (ev.target as HTMLElement).classList.contains("rel-drawing")) { hide(selNodes(sel)); ev.preventDefault(); }
  };
  const changeStyles = (s: StyleRules) => { setStyles(s); saveStyles(s); };

  /* ---------- Time strip (research 86 §2): the drawing as it stood at the end of one month ---------- */
  const tl = useMemo(() => timeline(edges), [edges]);
  const atIx = tl.months.length ? (at < 0 || at >= tl.months.length ? tl.months.length - 1 : at) : -1;
  const atMonth = timeOpen && atIx >= 0 ? tl.months[atIx] : null;
  const outside = useMemo(() => (atMonth ? outsideAt(nodes, edges, atMonth) : null), [atMonth, nodes, edges]);
  const outSet = useMemo(() => new Set(outside ? [...outside.nodes, ...outside.edges] : []), [outside]);

  /* ---------- Shortest path (research 86 §7; research 73 §8) between the two selected dots ---------- */
  const two = selNodes(sel).length === 2 ? selNodes(sel) : null;
  const findPath = () => {
    if (!two) return;
    const [a, b] = two;
    const words = (k: string) => { const n = byKey.get(k); return n ? (n.seed ? `${d.ref} (this case)` : nodeName(n)) : "?"; };
    const p = shortestPath(nodes.filter((n) => !outSet.has(n.key)), edges, a, b, outSet);
    if (!p) { setNote(`No path within ${PATH_MAX} steps between ${words(a)} and ${words(b)} among the dots drawn${outside ? " in this time window" : ""}. A path never runs through a hub.`); return; }
    const byE = new Map(edges.map((e) => [e.key, e]));
    const walk = p.nodes.map((k, i) => (i ? ` – ${byE.get(p.edges[i - 1])?.label ?? "linked"} – ${words(k)}` : words(k))).join("");
    setSel({ t: "many", nodes: p.nodes, edges: p.edges });
    setBehind({ text: queryForPath(p.nodes.map(graphId)), what: "the shortest path" });
    setNote(`Shortest path, ${p.edges.length === 1 ? "1 step" : `${p.edges.length} steps`}: ${walk}.${p.possible ? ` It uses ${p.possible === 1 ? "a possible link" : `${p.possible} possible links`}: a question to ask, not a finding.` : ""}`);
  };

  /* ---------- Saved views (research 86 §3; contract "Workspace") ---------- */
  const refreshViews = () => listViews().then((a) => setViews(a.state === "ok" ? a.data.views : "off"));
  const lasting = (ks: string[]) => [...new Set(ks.map((k) => lastingKey(k, d.mode)).filter((k): k is string => !!k))];
  const saveView = async (name: string) => {
    const v = engine.current;
    const keep = new Set(nodes.map((n) => n.key));
    const pos: Record<string, [number, number]> = {};
    if (v) for (const [k, xy] of Object.entries(v.positions())) { const lk = keep.has(k) && lastingKey(k, d.mode); if (lk) pos[lk] = xy; }
    setBusy(true);
    const x = await createView({
      name, caseRef: d.ref, dataAsAt: d.dataAsAt ?? undefined,
      nodes: lasting(nodes.map((n) => n.key)), relationships: lasting(edges.map((e) => e.key)),
      positions: pos, pinned: lasting((v?.getPinned() ?? []).filter((k) => keep.has(k))), hidden: lasting(hidden),
      style: styleRules(styles), layout: mode === "tree" ? "hierarchy" : "force",
      timeRanges: atMonth ? [{ to: atMonth }] : [],
      seed: { upTo, replay: replay.filter((r) => !("e" in r) || r.e) },
    });
    setBusy(false);
    setNote(x.ok ? `Saved the view “${name}”.` : `The view was not saved: ${x.message}.`);
    if (x.ok) refreshViews();
  };
  const openSaved = async (s: ViewSummary) => {
    setBusy(true);
    setNote(`Opening the view “${s.name}”…`);
    const a = await openView(s.id);
    if (a.state !== "ok") { setBusy(false); setNote(`The view did not open: ${a.state === "absent" ? "it is no longer there" : "the server did not answer"}.`); return; }
    const v = a.data.view;
    const seed = (v.seed ?? {}) as { upTo?: number; replay?: Replay[] };
    // Ask the graph again, step by step, as the view was made (V4: lasting keys, today's records).
    const fromLasting = (id: string, cur: Drawing) => (d.mode === "real" ? keyOfId(cur, id) ?? `g:${id}` : id);
    const upTo0 = Math.max(0, Math.min(Number(seed.upTo) || 0, Math.max(0, ...base.steps.map((x) => x.step))));
    let nodesAdd: DrawNode[] = [], edgesAdd: DrawEdge[] = [], ext: string[] = [], failed = 0;
    const cur = () => ({ ...base, nodes: [...base.nodes, ...nodesAdd], edges: [...base.edges, ...edgesAdd] });
    const rp = (Array.isArray(seed.replay) ? seed.replay : []).slice(0, 100);
    for (const r of rp) {
      const c = cur();
      if ("p" in r && typeof r.p === "string") {
        const have = keyOfId(c, r.p);
        if (have) { if (!ext.includes(have)) ext.push(have); continue; }
        const info = await loadNodeInfo(r.p);
        if (info.state !== "ok") { failed++; continue; }
        const n = toDrawNode(info.data.node);
        nodesAdd = [...nodesAdd, n]; ext.push(n.key);
      } else if ("e" in r && typeof r.e === "string" && r.e) {
        const on = new Set(visiblePart(c, upTo0, new Set(ext)).nodes.map((n) => n.key));
        const x = await expandNode(c, fromLasting(r.e, c), on, r.f);
        if (x.source === "none") { failed++; continue; }
        nodesAdd = [...nodesAdd, ...x.nodes]; edgesAdd = [...edgesAdd, ...x.edges];
        ext = [...new Set([...ext, ...x.keys, ...x.nodes.map((n) => n.key)])];
      }
    }
    const c = cur();
    const hid = (v.hidden ?? []).map((k) => fromLasting(k, c));
    const pos: Record<string, [number, number]> = {};
    for (const [k, xy] of Object.entries(v.positions ?? {})) pos[fromLasting(k, c)] = xy;
    setAdded({ nodes: nodesAdd, edges: edgesAdd });
    setExtra(ext); setHidden(hid); setUpTo(upTo0); setUndo([]); setReplay(rp); setSel(null); setGrewFrom(null);
    setStyles(stylesOf(v));
    setMode(v.layout === "hierarchy" ? "tree" : "force");
    const to = v.timeRanges?.[0]?.to;
    const visible = visiblePart(c, upTo0, new Set(ext), new Set(hid));
    const tlv = timeline(visible.edges);
    if (to && tlv.months.length) { setTimeOpen(true); setAt(Math.max(0, tlv.months.findIndex((m) => m >= to.slice(0, 7)))); } else { setTimeOpen(false); setAt(-1); }
    setPlace((p) => ({ n: (p?.n ?? 0) + 1, positions: pos, pinned: (v.pinned ?? []).map((k) => fromLasting(k, c)) }));
    const back = new Set(visible.nodes.map((n) => lastingKey(n.key, d.mode)));
    const gone = (v.nodes ?? []).filter((k) => !back.has(k)).length;
    setBusy(false);
    setPanel(null);
    setNote(`Opened the view “${v.name}” (saved ${v.updatedAt.slice(0, 10)}).${gone ? ` ${gone === 1 ? "1 dot" : `${gone} dots`} in it ${gone === 1 ? "is" : "are"} no longer in the records.` : ""}${failed ? ` ${failed === 1 ? "1 step" : `${failed} steps`} could not be asked again.` : ""}`);
  };
  const removeView = async (s: ViewSummary) => {
    setBusy(true);
    const x = await deleteView(s.id);
    setBusy(false);
    setNote(x.ok ? `Deleted the view “${s.name}”.` : `The view was not deleted: ${x.message}.`);
    if (x.ok) refreshViews();
  };

  /* ---------- Export: what is drawn, less hidden and out-of-window items (off on this server) ---------- */
  const exportSel = useMemo(() => ({
    nodes: [...new Set(nodes.filter((n) => !outSet.has(n.key)).map((n) => exportKey(n.key)).filter((k): k is string => !!k))],
    relationships: [...new Set(edges.filter((e) => !outSet.has(e.key)).map((e) => exportKey(e.key)).filter((k): k is string => !!k))],
  }), [nodes, edges, outSet]);
  const canExport = false;   // this server keeps no export log

  const next = d.steps.find((s) => s.step === upTo + 1);
  const notYet = d.nodes.filter((n) => n.step > upTo && !extraSet.has(n.key)).length;
  const possible = edges.filter((e) => e.status === "possible").length;
  const label = qbase ? `Query result: ${nodes.length === 1 ? "1 dot" : `${nodes.length} dots`}, ${edges.length === 1 ? "1 line" : `${edges.length} lines`}. Arrow keys move, Enter shows why, Shift+Enter adds to the selection, Control+E expands, Control+H hides, Control+F fits the selection, Escape clears, plus and minus zoom.` : `Relationships of ${d.ref}: ${nodes.length - 1 === 1 ? "1 party" : `${nodes.length - 1} parties`}, ${edges.length === 1 ? "1 line" : `${edges.length} lines`}${possible ? `, ${possible} possible` : ""}. Arrow keys move, Enter shows why, Shift+Enter adds to the selection, Control+E expands, Control+H hides, Control+F fits the selection, Escape clears, plus and minus zoom.`;
  const showDrawing = true;
  const showTable = tableOpen;
  // The time strip: under the drawing's frame on phones (inside .rel-graph, above the inspector), below it on desktop.
  const strip = showDrawing && timeOpen && atMonth && outside && (
    <TimeStrip
      months={tl.months} counts={tl.counts} at={atIx} onAt={setAt}
      shown={edges.length - outside.edges.length} total={edges.length} later={outside.edges.length} undated={outside.undated} dots={outside.nodes.length}
      onClose={() => { setTimeOpen(false); setAt(-1); }}
    />
  );
  // The side panel's sources act on the one selected dot, or on the case's firm.
  const target = sel?.t === "node" ? byKey.get(sel.key) : d.nodes.find((n) => n.seed);
  const drawing = showDrawing && (
    <div className="rel-graph">
      <div className="rel-scene">
        <RelDrawing d={d} part={part} sel={sel} onSelect={setSel} onExpand={expand} label={label} narrow={phone} styles={styles} mode={mode} grewFrom={grewFrom} out={outSet} handle={engine} place={place} />
        {!withCypher && <GraphSearch mode={d.mode} onPick={pick} />}
      </div>
      {phone && strip}
      <aside className="rel-inspector stack-sm" aria-label="Inspector" tabIndex={-1}>
        {sel ? (
          <SelDetail d={d} sel={sel} onSelect={setSel} me={d.ref} styles={styles} actions={{ expand, hide, canExpand: expandable, expandBy: expandWith }} />
        ) : (
          <>
            <Overview part={part} styles={styles} editing={editing} onEdit={setEditing} onSelect={setSel} sw={switches} />
            {editing && <StyleEditor k={editing} styles={styles} onChange={changeStyles} onClose={() => setEditing(null)} part={part} />}
            <p className="note-line">Pick a dot or a line to see why it is here. Double-click a dot to expand it; drag to pin it; Shift-click or Shift-drag to pick several. Pick two dots for the shortest path between them.</p>
          </>
        )}
        <GraphPanel target={target} part={part} styles={styles} expandBy={expandWith} />
      </aside>
    </div>
  );
  // One table: shown, or kept as a visually hidden copy for screen readers when closed, so its rows are never read twice.
  const table = <RelTable d={d} part={part} sel={sel} onSelect={setSel} interactive={showTable} />;
  const offNote = showTable && off.length > 0 && (
    <p className="note-line">{off.length === 1 ? `The ${off[0]} lines are` : `Lines of ${off.length} link types are`} switched off in the side panel and left out of the table.</p>
  );
  const toggle = (
    <button type="button" className="btn" aria-expanded={tableOpen} onClick={() => setTableOpen((o) => !o)}>
      {tableOpen ? "Hide the table" : "Show as a table"}
    </button>
  );
  const toolbar = showDrawing && (
    <div className="rel-toolbar" role="toolbar" aria-label="Drawing">
      <div className="seg" role="group" aria-label="Layout">
        <button type="button" aria-pressed={mode === "force"} onClick={() => setMode("force")}>Force</button>
        <button type="button" aria-pressed={mode === "tree"} onClick={() => setMode("tree")}>Tree</button>
      </div>
      <button type="button" className="btn" disabled={!undo.length} onClick={undoLast}>Undo</button>
      {/* Step 19: says what it does and how many; with none it stays focusable and says why (aria-disabled + visible reason). */}
      <button
        type="button" className="btn" aria-disabled={lone.length ? undefined : true}
        aria-describedby={lone.length ? undefined : `${loneId}-why`}
        onClick={() => (lone.length ? hide(lone) : setNote("No dots without lines right now: every dot drawn has at least one line."))}
      >
        {lone.length ? `Hide ${lone.length === 1 ? "1 dot" : `${lone.length} dots`} with no lines` : "Hide dots with no lines"}
      </button>
      {!lone.length && <span className="rel-tool-why small muted" id={`${loneId}-why`}>No dots without lines right now</span>}
      {hidden.length > 0 && (
        <button type="button" className="btn" onClick={() => { setUndo((u) => [...u, { kind: "hide", keys: [] }]); setHidden([]); setNote("All hidden dots shown again."); }}>
          Show {hidden.length === 1 ? "1 hidden dot" : `${hidden.length} hidden dots`}
        </button>
      )}
      {tl.months.length > 0 && (
        <button type="button" className="btn" aria-expanded={timeOpen} onClick={() => { setTimeOpen((o) => !o); setAt(-1); }}>Time</button>
      )}
      <button type="button" className="btn" disabled={!two} onClick={findPath}>Shortest path{two ? "" : " (pick 2 dots)"}</button>
      {views !== null && views !== "off" && (
        <button type="button" className="btn" aria-expanded={panel === "views"} onClick={() => setPanel((p) => (p === "views" ? null : "views"))}>Views{views.length ? ` (${views.length})` : ""}</button>
      )}
      {d.mode === "demo" ? (
        <button type="button" className="btn" disabled>Export CSV: off in the demo</button>
      ) : canExport && (
        <button type="button" className="btn" aria-expanded={panel === "export"} onClick={() => setPanel((p) => (p === "export" ? null : "export"))}>Export CSV</button>
      )}
      <span className="sr-only" role="status">{note}</span>
    </div>
  );
  const panels = showDrawing && (
    <>
      {panel === "views" && views !== null && views !== "off" && (
        <ViewsPanel views={views} me={d.ref} busy={busy} defaultName={`${d.ref}: ${nodes.length} dots`} onSave={saveView} onOpen={openSaved} onDelete={removeView} onClose={() => setPanel(null)} />
      )}
      {panel === "export" && canExport && <ExportPanel sel={exportSel} onDone={setNote} onClose={() => setPanel(null)} />}
    </>
  );
  // The graph page's one bar on top of the drawing: Search (as before) or Cypher.
  const queryBar = withCypher && showDrawing && (
    <div className="rel-query">
      <div className="rel-query-head">
        <div className="seg" role="group" aria-label="Ask the graph by">
          <button type="button" aria-pressed={ask === "search"} onClick={() => setAsk("search")}>Search</button>
          <button type="button" aria-pressed={ask === "cypher"} onClick={() => setAsk("cypher")}>Cypher</button>
        </div>
        {ask === "search" && <GraphSearch mode={d.mode} onPick={pick} />}
        {behind && <button type="button" className="btn ghost rel-cypher-link" onClick={showQuery}>Show the query</button>}
        {qbase && <button type="button" className="btn" onClick={backToCase}>Back to the drawing of {caseBase.ref}</button>}
      </div>
      {ask === "cypher" && <GraphCypher onAnswer={onCypher} fill={fillQ} />}
    </div>
  );
  return (
    <div className="stack-sm" onKeyDown={onKey}>
      {queryBar}{toolbar}{panels}{drawing}{!phone && strip}{qtable && <CypherTable a={qtable} />}<p className="small">{toggle}</p>{offNote}{table}
      {note && <p className="note-line" aria-hidden="true">{note}</p>}
      {(next || notYet > 0 || d.capped) && (
        <p className="small">
          {next && (
            <button type="button" className="btn" onClick={() => setUpTo(next.step)}>
              Show more: {next.label} ({next.nodes === 1 ? "1 more" : `${next.nodes} more`})
            </button>
          )}
          {notYet > 0 && <span className="muted"> and {notYet} more not shown yet</span>}
          {d.capped && <span className="muted"> · more than 200 links: open the analyst workspace to narrow them</span>}
        </p>
      )}
    </div>
  );
}


function FirmRef({ id, me }: { id: string | null; me?: string }) {
  if (!id) return <>a firm without a case reference</>;
  if (id === me) return <span className="mono">{id}</span>;
  return FIRM.test(id) ? <a className="mono" href={`#/case/${id}`}>{id}</a> : <span className="mono">{id}</span>;
}

/** A possible link reaches the officer only as a question (#163 own-evidence rule): what the records show, and whom to ask. */
function QuestionBlock({ q, me }: { q: RelQuestion; me: string }) {
  return (
    <article className="rel-item possible stack-sm" aria-label={`Possible link with ${q.other ?? "another firm"}`}>
      <div className="side-head">
        <h3 className="h-small"><Term t="Possible link">Possible link</Term> with <FirmRef id={q.other} /></h3>
        <span className="badge outline">{q.statusLabel}</span>
      </div>
      {q.question && <p className="small">{q.question}</p>}
      {q.recordReasons && q.recordReasons.length > 0 && (
        <ul className="plain small">{q.recordReasons.map((x) => <li key={x}>{x}</li>)}</ul>
      )}
      <p className="note-line">
        Suggested by the {q.model}.{" "}
        {q.askedOf === me ? "This firm is the one asked." : q.askedOf ? <><FirmRef id={q.askedOf} /> is the one asked.</> : ""}
      </p>
    </article>
  );
}
