import { useEffect, useId, useMemo, useRef, useState, type KeyboardEvent } from "react";
import {
  DEAL_KINDS, loadCase, loadDealings, loadDrawing, loadRelationships, loadRows, loadSchema,
  type CaseRelationships, type Dealings, type DrawEdge, type DrawNode, type Drawing, type ExpandFilter, type GNode, type GraphAnswer,
  type CypherAnswer, type RelGroup, type RelQuestion, caseRoutes, type CaseRoutes,
} from "../data";
import { RouteJourney, type RouteAsk } from "./RouteJourney";
import { routeInDrawing } from "../routeDrawing";
import { PLAIN_VIEW, routeList, type RouteView } from "../routeMoney";
import { ROUTE_EVENT, routeParam, dropRouteParam } from "../routeLink";
import { Term } from "../components";
import { andWords, copyFires, usePart } from "../parts";
import { GraphPanel, Overview, RelDrawing, RelTable, SelDetail, StyleEditor, loadStyles, nodeText, saveStyles, selNodes, visiblePart, withoutTypes, type Part, type Placement, type Sel, type TypeSwitches } from "./RelDrawing";
import { PHONE_MEDIA, type KindKey, type StyleRules } from "../graphStyle";
import type { LayoutMode, NeoGraphView } from "../graphView";
import { CLOSED, expandNode, fromCypher, graphId, keyOfId, localNeighbours, opens, toDrawNode } from "../graphSource";
import { STARTERS, queryForExpand, queryForPath, queryForPick } from "../cypherTeach";
import { lastingKey, outsideAt, PATH_MAX, shortestPath, timeline } from "../graphTools";
import { nodeName } from "../relLayout";
import { isStaticSite, relateReady } from "../relate/client";
import { graphHref } from "../caseKey";
import { GraphSearch } from "./GraphSearch";
import { CypherTable, GraphCypher, type CypherHow } from "./GraphCypher";
import { TimeStrip } from "./GraphTools";
import { dealingsPart, drawnGroups } from "../dealings";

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
      r.groups.length === 1 && !others(r.groups[0], r.ref).length
        ? `A relationship check fired on this firm's own records (${andList(r.groups[0].checks.map((c) => c.name.charAt(0).toLowerCase() + c.name.slice(1)))}).`
        : r.groups.length === 1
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

export function RelationshipsPanel({ refId, proof }: { refId: string; proof?: ReadonlySet<string> }) {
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
        <RelBody r={a.data} proof={proof} />
      )}
    </section>
  );
}

function RelBody({ r, proof }: { r: CaseRelationships; proof?: ReadonlySet<string> }) {
  const [d, setD] = useState<GraphAnswer<Drawing> | null>(null);
  useEffect(() => {
    setD(null);
    let live = true;
    loadDrawing(r.ref).then((x) => live && setD(x));
    return () => { live = false; };
  }, [r.ref]);
  const drawn = d?.state === "ok" && d.data.nodes.length > 1;
  const questions = [...r.questions].sort((x, y) => x.id.localeCompare(y.id));   // a fixed order, never by rank (Graph Interaction Rule 6)
  const fires = copyFires(usePart()?.st);   // pd1: a link accepted in Prepare made a check fire on the copy
  return (
    <>
      <p className="band-main">{fires.length ? relSentence(r).replace(", and no possible link names it.", " in the office's records.") : relSentence(r)}</p>
      {fires.length > 0 && (
        <p className="small">
          On this case's copy, with the link accepted in Prepare, {andWords(fires)} also fires. The drawing does not draw accepted links.
        </p>
      )}
      {d === null ? (
        <p className="muted small" role="status">Drawing this firm's links…</p>
      ) : drawn ? (
        <DrawingBlock d={(d as { data: Drawing }).data} proof={proof} caseRef={r.ref} />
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

/** A group case's one drawing (4zk), high on its page: every member firm as this case, the one asked marked, and the
 * parties and records that link them first. Side panel open and table shown by default, like the one-firm drawing (4zn). */
export function GroupDrawingPanel({ groupKey, proof }: { groupKey: string; proof?: ReadonlySet<string> }) {
  const [d, setD] = useState<GraphAnswer<Drawing> | null>(null);
  useEffect(() => {
    setD(null);
    let live = true;
    loadDrawing(groupKey).then((x) => live && setD(x));
    return () => { live = false; };
  }, [groupKey]);
  const data = d?.state === "ok" ? d.data : null;
  const linking = (data?.linking ?? []).map((k) => data!.nodes.find((n) => n.key === k)).filter((n): n is DrawNode => !!n);
  const n = (data?.members ?? []).length;
  const asked = data?.nodes.find((x) => x.asked)?.ref ?? "";
  return (
    <section className="card stack-sm" aria-labelledby="gdraw-h" aria-busy={d === null}>
      <h2 id="gdraw-h">The links as a drawing</h2>
      {d === null ? (
        <p className="muted small" role="status">Drawing the firms of this case…</p>
      ) : !data || data.nodes.length < 2 ? (
        <p className="muted small">The drawing did not answer for this case{d.state === "error" ? ` (${d.message})` : ""}. The records are listed under each check below.</p>
      ) : (
        <>
          <p className="small">
            The {n} firms of this case{linking.length
              ? <> and what links them: {linking.map((x, i) => <span key={x.key}>{i ? (i === linking.length - 1 ? " and " : ", ") : ""}<strong>{nodeName(x)}</strong></span>)}</>
              : <>, and the lines between them</>}. The request goes to <span className="mono">{asked}</span>, marked “the one asked”. Every line carries its records; pick one to see them.{" "}
            <a href={graphHref(groupKey)}>See this in the graph</a>
          </p>
          <DrawingBlock d={data} proof={proof} />
        </>
      )}
    </section>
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

/** Toolbar → drawing beside its inspector (desktop; phones: the table first, "Show drawing") → "Show more" (one source
 * family a step). Selection is one state, so a row and a dot stay in step both ways. Expand (double-click) and Hide are
 * undoable (P14, P16). Screen readers always get the table: when it is not on screen it is kept as a visually hidden
 * copy. */
/** The graph page (#/graph): one firm's drawing to start from, with search and the Cypher box on top. Every dot, line and
 * query answer comes from the Relate store through the server's read-only connection. */
/** Which store Search and Cypher read (4zx0): the office graph server when it runs, else the demo file plays it. */
function StoreLine() {
  const [store, setStore] = useState<string | null>(null);
  useEffect(() => {
    if (isStaticSite) return;
    let live = true;
    loadSchema().then((a) => { if (live && a.state === "ok" && a.data.store) setStore(a.data.store); });
    return () => { live = false; };
  }, []);
  if (isStaticSite) return <p className="note-line rel-store">In your browser one Relate copy plays the office store; in an office it is a server.</p>;
  if (!store) return null;
  return store === "Demo file"
    ? <p className="note-line rel-store">Reads the demo file: no office server is running, so the demo file plays the office store.</p>
    : <p className="note-line rel-store">Reads the {store.replace(/^Office store · /, "office store (")}{store.startsWith("Office store · ") ? ")" : ""}.</p>;
}

export function GraphExplorer({ seed, finding, starter }: { seed: string | null; finding?: { caseRef: string; check: string } | null; starter?: number | null }) {
  const [d, setD] = useState<GraphAnswer<Drawing> | null>(null);
  const [caption, setCaption] = useState<string | null>(null);
  // From a case page's "Run it in the Cypher box": the finding's own query, put in the box (not run).
  // From #/graph?q=<n>: that starter, put in the box and run (4p). A bare #/graph (seed null) opens on the worklist's
  // top case with its neighbourhood two steps out (4u), so the first picture is one connected story.
  const [fill0, setFill0] = useState<{ text: string; words: string; run?: boolean } | null>(null);
  const fCase = finding?.caseRef, fCheck = finding?.check;
  useEffect(() => {
    setD(null);
    setCaption(null);
    let live = true;
    if (seed) loadDrawing(seed).then((x) => live && setD(x));
    else firstPicture().then(([x, words]) => { if (live) { setD(x); setCaption(words); } });
    return () => { live = false; };
  }, [seed]);
  useEffect(() => {
    setFill0(null);
    if (!fCase || !fCheck) {
      const st = starter != null ? STARTERS[starter - 1] : undefined;
      if (st) setFill0({ text: st.query, words: `Starter query “${st.title}”: ${st.finds}`, run: true });
      return;
    }
    let live = true;
    loadCase(fCase).then((c) => {
      const h = c.hits.find((x) => x.id === fCheck);
      if (live) setFill0(h?.cypher ? { text: h.cypher.run, words: `${fCheck} on ${fCase.split("+").join(" + ")}: the check's own query from ${h.cypher.file}, narrowed to this finding. Press Run or Ctrl+Enter to run it on Relate.` } : null);
    }).catch(() => live && setFill0(null));
    return () => { live = false; };
  }, [fCase, fCheck, starter]);
  if (d === null) return <p className="muted" role="status">Reading the graph from Relate…</p>;
  if (d.state !== "ok") return <p className="muted">The graph did not answer ({d.state === "error" ? d.message : d.state}). Is <code>python server.py</code> running?</p>;
  // The first picture opens with the short Search bar, so the drawing is on the first screen; Cypher is one press away.
  return <DrawingBlock d={d.data} cypher startWith={caption ? "search" : "cypher"} fill0={fill0} caption={caption} />;
}

/** Firms drawn around each party in the first picture, at most. */
const FIRST_PER_PARTY = 6;
/** Firms "Draw these firms" adds from a party's dealings, at most. */
const DRAW_DEALINGS = 40;

/** The graph page's first picture (4u): the worklist's top case (read from worklist.json) in the middle, its parties, and
 * the other firms each party deals with, two steps out; every firm of the case is marked as this case. */
async function firstPicture(): Promise<[GraphAnswer<Drawing>, string | null]> {
  const rows = await loadRows().catch(() => []);
  const top = rows[0]?.ref;
  if (!top) return [await loadDrawing("NV-T-047"), null];
  const members = top.split("+");
  const a = await loadDrawing(members[0]);
  if (a.state !== "ok") return [a, null];
  let d: Drawing = { ...a.data, nodes: a.data.nodes.map((n) => (n.ref && members.includes(n.ref) ? { ...n, seed: true } : n)) };
  const parties = d.nodes.filter((n) => DEAL_KINDS.has(n.kind) && !n.hub && !n.seed);
  const answers = await Promise.all(parties.map((n) => loadDealings(graphId(n.key))));
  let more = 0;
  parties.forEach((n, i) => {
    const x = answers[i];
    if (x.state !== "ok") return;
    const part = dealingsPart(d, n.key, x.data, FIRST_PER_PARTY);
    more += Math.max(0, x.data.firms.length - FIRST_PER_PARTY);
    d = { ...d, nodes: [...d.nodes, ...part.nodes], edges: [...d.edges, ...part.edges] };
  });
  const name = (ref: string) => d.nodes.find((n) => n.ref === ref)?.label ?? ref;
  const who = members.map((m) => `${name(m)} (${m})`).join(" and ");
  const words = `Top of today's worklist: ${who}, highlighted, with the parties on ${members.length > 1 ? "their" : "its"} records and the other firms those deal with (two steps out${more ? `; ${more} more not drawn` : ""}). Pick a dot, then “Who else does it deal with?”.`;
  return [{ state: "ok", data: { ...d, total: d.edges.length } }, words];
}

export function DrawingBlock({ d: caseBase, cypher = false, startWith = "search", fill0 = null, caption = null, proof, caseRef }: {
  d: Drawing; cypher?: boolean; startWith?: "search" | "cypher";
  /** A one-firm case page (4zy): routes are asked of Relate on this case's copy. Absent on group and graph pages. */
  caseRef?: string;
  /** Case pages: the fired checks' proof record ids; the table lists their links first and shows 8 rows at a time (4zq). */
  proof?: ReadonlySet<string>;
  /** One line saying what the opening drawing shows and why (the graph page's first picture). */
  caption?: string | null;
  /** Text to put in the Cypher box when the page opens (a finding's query from the case page). */
  fill0?: { text: string; words: string; run?: boolean } | null;
}) {
  // cypher: the graph page's Cypher box (read-only). The case page never passes it.
  const withCypher = cypher && caseBase.mode === "demo";
  const [ask, setAsk] = useState<"search" | "cypher">(startWith);
  // A query that replaced the drawing becomes its base; Undo (or "Back to …") brings the case's drawing back.
  const [qbase, setQbase] = useState<Drawing | null>(null);
  const [qtable, setQtable] = useState<CypherAnswer | null>(null);
  // "Show the query": the read query behind the last click (search pick, expand, Expand by, a source's Show, a path).
  const [behind, setBehind] = useState<{ text: string; what: string } | null>(null);
  const [fillQ, setFillQ] = useState<{ text: string; words: string; n: number; run?: boolean } | null>(null);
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
  const [timeOpen, setTimeOpen] = useState(false);
  const [moreOpen, setMoreOpen] = useState(false);
  const [at, setAt] = useState(-1);                // index into the timeline's months; -1 = the last
  const [place] = useState<Placement | null>(null);
  // A route (4zy): what was asked, Relate's answer, the route and step shown, and whether the officer clicked away.
  const [route, setRoute] = useState<{ ask: RouteAsk; res: CaseRoutes | null; busy: boolean; timeout: boolean;
    pick: number; cur: number; away: boolean; added: number; undoAt: number;
    /** Follow the money and a tie swapped in (4zz); the payment lit on the drawing. */
    view: RouteView; lit: string | null } | null>(null);
  const engine = useRef<NeoGraphView | null>(null);
  useEffect(() => {
    if (typeof matchMedia !== "function") return;
    const m = matchMedia(PHONE);
    const f = () => setPhone(m.matches);
    m.addEventListener("change", f);
    return () => m.removeEventListener("change", f);
  }, []);
  useEffect(() => { setUpTo(0); setSel(null); setExtra([]); setHidden([]); setUndo([]); setGrewFrom(null); setAdded({ nodes: [], edges: [] }); setReplay([]); setTimeOpen(false); setAt(-1); setRoute(null); }, [base]);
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
  const byKey = useMemo(() => new Map(d.nodes.map((n) => [n.key, n])), [d]);
  // The open route's dots and lines in this drawing, per step (routeDrawing.ts).
  const routeView = useMemo(() => (route?.res ? routeList(route.res, route.view) : []), [route?.res, route?.view]);
  const shownRoute = route && !route.busy ? routeView[route.pick] ?? null : null;
  const onRoute = useMemo(() => (shownRoute && route?.res
    ? routeInDrawing(d, shownRoute, route.res.kinds ?? {}, route.res.names ?? {}) : null), [d, shownRoute, route?.res]);
  const routeKeys = useMemo(() => new Set(onRoute ? onRoute.steps.flatMap((s) => [...s.dots, ...s.lines]) : []), [onRoute]);
  // While a route is open its dots and lines show even if hidden or their link type is switched off (i2's hidden items).
  const viewPart = useMemo<Part>(() => {
    if (!onRoute) return part;
    const have = new Set([...part.nodes.map((n) => n.key), ...part.edges.map((e) => e.key)]);
    const more = d.nodes.filter((n) => routeKeys.has(n.key) && !have.has(n.key));
    const moreE = d.edges.filter((e) => routeKeys.has(e.key) && !have.has(e.key));
    return more.length || moreE.length ? { nodes: [...part.nodes, ...more], edges: [...part.edges, ...moreE] } : part;
  }, [part, onRoute, routeKeys, d]);
  const routeUses = useMemo(() => {
    if (!onRoute) return [];
    const kinds = new Set<string>();
    for (const e of d.edges) if (routeKeys.has(e.key) && offSet.has(e.label)) kinds.add(`${e.label} lines`);
    if (onRoute.steps.some((s) => s.dots.some((k) => hiddenSet.has(k)))) kinds.add("dots you hid");
    return [...kinds];
  }, [onRoute, routeKeys, d, offSet, hiddenSet]);
  const { nodes, edges } = viewPart;
  const shown = useMemo(() => new Set(nodes.map((n) => n.key)), [nodes]);
  const dim = useMemo(() => (onRoute ? new Set([...nodes.map((n) => n.key), ...edges.map((e) => e.key)].filter((k) => !routeKeys.has(k))) : undefined), [onRoute, nodes, edges, routeKeys]);
  const stepOf = useMemo(() => (onRoute ? new Map(onRoute.steps.flatMap((s, i) => s.lines.map((k) => [k, i + 1] as [string, number]))) : undefined), [onRoute]);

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
  /** "Who else does it deal with?" → Draw: the party's firms as dots, joined to it by one line per kind of tie. Undoable. */
  const drawDealings = (k: string, a: Dealings) => {
    const x = dealingsPart(d, k, a, DRAW_DEALINGS);
    const add = [...new Set([...x.nodes.map((m) => m.key), ...x.keys])].filter((y) => !shown.has(y));
    if (!add.length && !x.edges.length) { setNote(`All of ${a.node.caption}'s firms are already drawn.`); return; }
    setAdded((p) => ({ nodes: [...p.nodes, ...x.nodes], edges: [...p.edges, ...x.edges] }));
    setHidden((h) => h.filter((y) => !add.includes(y)));
    setExtra((y) => [...y, ...add]);
    setUndo((u) => [...u, { kind: "expand", keys: add, nodes: x.nodes.map((m) => m.key), edges: x.edges.map((e) => e.key) }]);
    setReplay((r) => [...r, { e: "" }]);
    setGrewFrom(k);
    setNote(`${add.length === 1 ? "1 firm" : `${add.length} firms`} that ${a.node.caption} deals with drawn${a.firms.length > DRAW_DEALINGS ? ` (the ${DRAW_DEALINGS} with most records)` : ""}.`);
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
    setNote(`Back to the drawing of ${caseBase.ref}; the query is still in the box to run again.`);
  };
  const onCypher = (a: CypherAnswer, how: CypherHow): string => {
    const rows = a.shown === 1 ? "1 row" : `${a.shown} rows`;
    const tail = [...a.notes].join(" ");
    setQtable(a.table && a.rows.length ? a : null);
    const inTable = a.table && a.rows.length ? " The values are in the query table under the drawing." : "";
    if (!a.graph) {
      const words = a.shown ? `${rows}, nothing to draw.${inTable}${tail ? ` ${tail}` : ""}` : "No rows: nothing matched.";
      setNote("");   // the Cypher box shows these words (role=status); not twice (4p)
      return words;
    }
    setGrewFrom(null);
    setSel(null);
    if (how === "replace") {
      const x = fromCypher(a.nodes, a.relationships);
      setUndo((u) => [...u, { kind: "cypher-replace", keys: [], before: snapshot() }]);
      setQbase({ ...caseBase, nodes: x.nodes, edges: x.edges, steps: [], total: x.edges.length, capped: false });
      setAdded({ nodes: [], edges: [] }); setExtra([]); setHidden([]); setOff([]); setUpTo(0); setReplay([]);
      const words = `${rows}: ${x.nodes.length === 1 ? "1 dot" : `${x.nodes.length} dots`} and ${x.edges.length === 1 ? "1 line" : `${x.edges.length} lines`} drawn in place of the drawing.${inTable}${tail ? ` ${tail}` : ""} “Clear the query result” shows ${caseBase.ref}'s links instead.`;
      setNote("");   // the Cypher box shows these words (role=status); not twice (4p)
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
    setNote("");   // the Cypher box shows these words (role=status); not twice (4p)
    return words;
  };
  const onKey = (ev: KeyboardEvent<HTMLDivElement>) => {
    const mod = ev.metaKey || ev.ctrlKey, key = ev.key.toLowerCase();
    const inDrawing = (ev.target as HTMLElement).classList.contains("rel-drawing");
    const typing = /^(INPUT|TEXTAREA|SELECT)$/.test((ev.target as HTMLElement).tagName);
    // A route (4zy): [ and ] step back and on while the drawing or the panel has focus; Esc closes it.
    if (route && onRoute && !typing && !mod && (ev.key === "[" || ev.key === "]")) {
      stepTo(route.cur + (ev.key === "]" ? 1 : -1));
      ev.preventDefault();
      return;
    }
    if (route && !typing && ev.key === "Escape") { closeRoute(); return; }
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

  /* ---------- Routes (4zy): how a dot is linked to the case firm, asked of Relate on the case copy ---------- */
  const caseNode = d.nodes.find((n) => n.seed);
  const caseName = caseNode ? nodeName(caseNode) : d.ref;
  const reduced = typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;
  /** Light one step: the yellow ring on its dots and lines; the panel marks it current. */
  const lightStep = (i: number, r = onRoute) => {
    const st = r?.steps[i];
    if (st) setSel(st.dots.length + st.lines.length ? { t: "many", nodes: st.dots, edges: st.lines } : null);
  };
  const askRoute = async (fromKey: string, toKey?: string) => {
    if (!caseRef) return;
    let a = fromKey, b = toKey;
    if (b && byKey.get(a)?.seed) [a, b] = [b, a];          // the case firm is always the far end
    if (b && byKey.get(b)?.seed) b = undefined;
    const fa = byKey.get(a), fb = b ? byKey.get(b) : caseNode;
    const ask: RouteAsk = { from: graphId(a), to: b ? graphId(b) : undefined, fromName: fa ? nodeName(fa) : graphId(a),
      toName: fb ? nodeName(fb) : caseName, two: !!b };
    setTimeOpen(false); setAt(-1);                          // a route closes the time strip: the two fades never mix
    setRoute({ ask, res: null, busy: true, timeout: false, pick: 0, cur: 0, away: false, added: 0, undoAt: -1, view: PLAIN_VIEW, lit: null });
    const x = await caseRoutes(caseRef, ask.from, ask.to);
    if (!x.ok && !x.timeout && toKey) {                     // the API did not answer: the drawn dots' own search
      setRoute(null);
      findPathLocal(fromKey, toKey);
      return;
    }
    const res = x.ok ? x.data : null;
    if (!fa && res?.names?.[ask.from]) ask.fromName = res.names[ask.from];   // a record not on the drawing (deep link)
    setRoute({ ask, res, busy: false, timeout: !x.ok && !!x.timeout, pick: 0, cur: 0, away: false, added: 0, undoAt: -1, view: PLAIN_VIEW, lit: null });
    if (res?.routes.length) showRoute(res, 0, PLAIN_VIEW);
    else setNote(x.ok ? "No route shown." : "Relate did not answer in time.");
  };
  // The route deep link (4zz): #/case/<ref>?route=<id> opens the route from <id> to the case firm, on load, on a hash
  // change, or when "See the route" is clicked again on the same link; the drawing scrolls into view.
  const graphBox = useRef<HTMLDivElement | null>(null);
  const askLatest = useRef(askRoute);
  askLatest.current = askRoute;
  const dLatest = useRef(d);
  dLatest.current = d;
  useEffect(() => {
    if (!caseRef) return;
    const go = () => {
      const id = routeParam();
      if (!id || id === caseRef) return;
      const into = () => graphBox.current?.scrollIntoView({ block: "start", behavior: reduced ? "auto" : "smooth" });
      into();
      void askLatest.current(keyOfId(dLatest.current, id) ?? `g:${id}`).then(into);   // again once answered (the static site loads first)
    };
    const t = window.setTimeout(go, 0);
    window.addEventListener("hashchange", go);
    window.addEventListener(ROUTE_EVENT, go);
    return () => { window.clearTimeout(t); window.removeEventListener("hashchange", go); window.removeEventListener(ROUTE_EVENT, go); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [caseRef, caseBase]);
  /** Put a route on the drawing: add the dots it needs (undoable), light step 1, fit the camera to it. */
  const showRoute = (res: CaseRoutes, pick: number, view: RouteView) => {
    const list = routeList(res, view);
    pick = Math.max(0, Math.min(pick, list.length - 1));
    const r = list[pick];
    if (!r) { setRoute((cur) => cur && { ...cur, res, pick: 0, cur: 0, away: false, view, lit: null }); setSel(null); setNote("No route left under Follow the money."); return; }
    const m = routeInDrawing(d, r, res.kinds ?? {}, res.names ?? {});
    const want = [...new Set(m.steps.flatMap((s) => s.dots))];
    const fresh = want.filter((k) => !shown.has(k) && !extra.includes(k));
    if (m.nodes.length || m.edges.length || fresh.length) {
      setAdded((p) => ({ nodes: [...p.nodes, ...m.nodes], edges: [...p.edges, ...m.edges] }));
      setExtra((y) => [...y, ...fresh]);
      setUndo((u) => [...u, { kind: "expand", keys: fresh, nodes: m.nodes.map((n) => n.key), edges: m.edges.map((e) => e.key) }]);
    }
    setRoute((cur) => cur && { ...cur, res, pick, cur: 0, away: false, view, lit: null, added: fresh.length, undoAt: fresh.length ? undo.length : -1 });
    const st = m.steps[0];
    setSel(st ? { t: "many", nodes: st.dots, edges: st.lines } : null);
    setNote(`${r.name}: ${r.steps.length === 1 ? "1 step" : `${r.steps.length} steps`}. Step 1: ${r.steps[0]?.text ?? ""}`);
    setTimeout(() => engine.current?.fit(!reduced, want), 60);
  };
  const stepTo = (i: number) => {
    if (!route || !onRoute || i < 0 || i >= onRoute.steps.length) return;
    setRoute({ ...route, cur: i, away: false, lit: null });
    lightStep(i);
  };
  /** A payment row (4zz): light the drawing's line that carries it, and its two ends. */
  const lightPayment = (id: string | null) => {
    if (!route) return;
    setRoute((cur) => cur && { ...cur, lit: id });
    if (!id) { lightStep(route.cur); return; }
    const lines = d.edges.filter((e) => routeKeys.has(e.key) && e.records.includes(id));
    if (!lines.length) { setNote(`Payment ${id} has no line of its own on the drawing.`); return; }
    setSel({ t: "many", nodes: [...new Set(lines.flatMap((e) => [e.from, e.to]))], edges: lines.map((e) => e.key) });
    const p = shownRoute?.steps.flatMap((s) => s.payments ?? []).find((x) => x.id === id);
    if (p) setNote(`Payment ${id}: ${p.fromName} paid ${p.toName} ${p.amount.toFixed(2)} XTS on ${p.date ?? "an unknown day"}.`);
  };
  const closeRoute = () => { setRoute(null); setSel(null); setNote("Route closed."); dropRouteParam(); };
  const undoRoute = () => { undoLast(); if (route) setRoute({ ...route, added: 0, undoAt: -1 }); };
  /** A click on the drawing while a route is open: a route dot or line makes its step current; anything else shows its
   * own inspector, with "Back to the route" first. */
  const onPick = (s2: Sel) => {
    if (!route || !onRoute) { setSel(s2); return; }
    const k = s2?.t === "node" || s2?.t === "edge" ? s2.key : null;
    const i = k ? onRoute.steps.findIndex((st) => st.dots.includes(k) || st.lines.includes(k)) : -1;
    if (i >= 0 && s2?.t === "edge") { setRoute({ ...route, cur: i, away: false }); lightStep(i); return; }
    if (i >= 0 && s2?.t === "node" && !(byKey.get(k!)?.seed)) {
      const j = onRoute.steps.findIndex((st) => st.dots.includes(k!) && st.dots.indexOf(k!) > 0);
      const at = j >= 0 ? j : i;
      setRoute({ ...route, cur: at, away: false }); lightStep(at); return;
    }
    setSel(s2);
    setRoute({ ...route, away: !!s2 });
    if (!s2) setRoute(null);
  };

  /* ---------- "How are these two linked?" between the two selected dots: a route from Relate on a case page; on
     the graph and group pages (no case copy), the drawn dots' own shortest path (research 86 §7) ---------- */
  const two = selNodes(sel).length === 2 ? selNodes(sel) : null;
  const findPath = () => {
    if (!two) return;
    if (caseRef) { void askRoute(two[0], two[1]); return; }
    findPathLocal(two[0], two[1]);
  };
  const findPathLocal = (a0: string, b0: string) => {
    const [a, b] = [a0, b0];
    const words = (k: string) => { const n = byKey.get(k); return n ? (n.seed ? `${n.ref ?? d.ref} (this case)` : nodeName(n)) : "?"; };
    const p = shortestPath(nodes.filter((n) => !outSet.has(n.key)), edges, a, b, outSet);
    if (!p) { setNote(`No path within ${PATH_MAX} steps between ${words(a)} and ${words(b)} among the dots drawn${outside ? " in this time window" : ""}. A path never runs through a hub.`); return; }
    const byE = new Map(edges.map((e) => [e.key, e]));
    const walk = p.nodes.map((k, i) => (i ? ` – ${byE.get(p.edges[i - 1])?.label ?? "linked"} – ${words(k)}` : words(k))).join("");
    setSel({ t: "many", nodes: p.nodes, edges: p.edges });
    setBehind({ text: queryForPath(p.nodes.map(graphId)), what: "the shortest path" });
    setNote(`Among the dots drawn, the shortest path is ${p.edges.length === 1 ? "1 step" : `${p.edges.length} steps`}: ${walk}.${p.possible ? ` It uses ${p.possible === 1 ? "a possible link" : `${p.possible} possible links`}: a question to ask, not a finding.` : ""}`);
  };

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
    <div className="rel-graph" ref={graphBox}>
      <div className="rel-scene">
        <RelDrawing d={d} part={viewPart} sel={sel} onSelect={onPick} onExpand={expand} label={label} narrow={phone} styles={styles} mode={mode} grewFrom={grewFrom} out={outSet} dim={dim} stepOf={stepOf} handle={engine} place={place} />
        {!withCypher && <GraphSearch mode={d.mode} onPick={pick} />}
      </div>
      {phone && strip}
      <aside className="rel-inspector stack-sm" aria-label="Inspector" tabIndex={-1}>
        {route && !route.away ? (
          <RouteJourney ask={route.ask} res={route.res} busy={route.busy} timeout={route.timeout}
            list={routeView} view={route.view} onView={(v) => route.res && showRoute(route.res, v.tie !== route.view.tie ? route.res.routes.length - 1 : 0, v)}
            loading={isStaticSite && !relateReady()} lit={route.lit} onPay={lightPayment}
            pick={route.pick} onPick={(i) => route.res && showRoute(route.res, i, route.view)} cur={route.cur} onStep={stepTo}
            onClose={closeRoute} onRetry={() => void askRoute(keyOfId(d, route.ask.from) ?? route.ask.from, route.ask.to ? keyOfId(d, route.ask.to) ?? undefined : undefined)}
            added={route.added} onUndo={undoRoute} uses={routeUses} />
        ) : sel ? (
          <>
            {route && <p className="small"><button type="button" className="btn" onClick={() => { setRoute({ ...route, away: false }); lightStep(route.cur); }}>Back to the route</button></p>}
            <SelDetail d={d} sel={sel} onSelect={onPick} me={d.ref} styles={styles} actions={{ expand, hide, canExpand: expandable, expandBy: expandWith, drawDealings,
              ...(caseRef ? { route: { to: caseName, ask: (k: string) => void askRoute(k), busy: !!route?.busy } } : {}) }} />
          </>
        ) : (
          <>
            <Overview part={part} styles={styles} editing={editing} onEdit={setEditing} onSelect={setSel} sw={switches} />
            {editing && <StyleEditor k={editing} styles={styles} onChange={changeStyles} onClose={() => setEditing(null)} part={part} />}
            <p className="note-line">Pick a dot or a line to see why it is here. Double-click a dot to expand it; drag to pin it; Shift-click or Shift-drag to pick several. Pick two dots to ask how they are linked.</p>
          </>
        )}
        {/* While a route is open the panel is the route alone (fin1): the firm's sources below it read as part of the route. */}
        {!(route && !route.away) && <GraphPanel target={target} part={part} styles={styles} expandBy={expandWith} />}
      </aside>
    </div>
  );
  // One table: shown, or kept as a visually hidden copy for screen readers when closed, so its rows are never read twice.
  const table = <RelTable d={d} part={part} sel={sel} onSelect={onPick} interactive={showTable} proof={qbase ? undefined : proof} />;
  const offNote = showTable && off.length > 0 && (
    <p className="note-line">{off.length === 1 ? `The ${off[0]} lines are` : `Lines of ${off.length} link types are`} switched off in the side panel and left out of the table.</p>
  );
  const toggle = (
    <button type="button" className="btn" aria-expanded={tableOpen} onClick={() => setTableOpen((o) => !o)}>
      {tableOpen ? "Hide the table" : "Show as a table"}
    </button>
  );
  // The drawing's toolbar (4p): layout, then only what can act now; the rarer tools sit behind one "More".
  const hasMore = tl.months.length > 0 || lone.length > 0;
  const toolbar = showDrawing && (
    <div className="stack-sm">
      <div className="rel-toolbar" role="toolbar" aria-label="Drawing">
        <div className="seg" role="group" aria-label="Layout">
          <button type="button" aria-pressed={mode === "force"} onClick={() => setMode("force")}>Force</button>
          <button type="button" aria-pressed={mode === "tree"} onClick={() => setMode("tree")}>Tree</button>
        </div>
        {undo.length > 0 && <button type="button" className="btn" onClick={undoLast}>Undo</button>}
        {hidden.length > 0 && (
          <button type="button" className="btn" onClick={() => { setUndo((u) => [...u, { kind: "hide", keys: [] }]); setHidden([]); setNote("All hidden dots shown again."); }}>
            Show {hidden.length === 1 ? "1 hidden dot" : `${hidden.length} hidden dots`}
          </button>
        )}
        {two && <button type="button" className="btn" onClick={findPath} disabled={!!route?.busy}>{route?.busy ? "Asking Relate…" : "How are these two linked?"}</button>}
        {hasMore && (
          <button type="button" className="btn" aria-expanded={moreOpen} aria-controls={`${loneId}-more`} onClick={() => setMoreOpen((o) => !o)}>
            {moreOpen ? "Fewer tools" : "More tools"}
          </button>
        )}
        <span className="sr-only" role="status">{note}</span>
      </div>
      {hasMore && moreOpen && (
        <div className="rel-toolbar" id={`${loneId}-more`} role="group" aria-label="More drawing tools">
          {tl.months.length > 0 && (
            <button type="button" className="btn" aria-expanded={timeOpen} onClick={() => { setTimeOpen((o) => !o); setAt(-1); }}>{timeOpen ? "Hide the time strip" : "Time strip"}</button>
          )}
          {lone.length > 0 && (
            <button type="button" className="btn" onClick={() => hide(lone)}>
              Hide {lone.length === 1 ? "1 dot" : `${lone.length} dots`} with no lines
            </button>
          )}
        </div>
      )}
    </div>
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
        {qbase && <button type="button" className="btn" onClick={backToCase}>Clear the query result</button>}
      </div>
      <StoreLine />
      {ask === "cypher" && <GraphCypher onAnswer={onCypher} fill={fillQ} />}
    </div>
  );
  // A query that draws several unconnected groups: name each, so a newcomer does not read them as one picture (4u).
  // On the graph page any drawing counts (a search pick can start a second group); on a case page only a query's.
  const groups = useMemo(() => (qbase || withCypher ? drawnGroups(nodes, edges) : []), [qbase, withCypher, nodes, edges]);
  const GROUPS_SHOWN = 6;
  const groupList = groups.length > 1 && (
    <div className="rel-groups stack-sm">
      <p className="small"><strong>{groups.length} separate groups</strong>: nothing drawn links one group to another, so firms in different groups are not linked here.</p>
      <ul className="plain small">
        {groups.slice(0, GROUPS_SHOWN).map((g) => (
          <li key={g.nodes[0]}>
            <button type="button" className="linkish" onClick={() => setSel(g.nodes.length === 1 ? { t: "node", key: g.nodes[0] } : { t: "many", nodes: g.nodes, edges: g.edges })}>{g.name}</button>
          </li>
        ))}
        {groups.length > GROUPS_SHOWN && <li className="muted">and {groups.length - GROUPS_SHOWN} more groups</li>}
      </ul>
    </div>
  );
  // The first picture's caption holds only while the drawing is that picture.
  const firstCaption = caption && !qbase && !added.nodes.length && <p className="small rel-caption">{phone ? caption.replace(/, highlighted, with the parties.*\)\./, " in orange, and who it deals with, two steps out.") : caption}</p>;
  return (
    <div className="stack-sm" onKeyDown={onKey}>
      {queryBar}{firstCaption}{toolbar}{groupList}{drawing}{!phone && strip}{qtable && <CypherTable a={qtable} />}<p className="small">{toggle}</p>{offNote}{table}
      {note && <p className="note-line" aria-hidden="true">{note}</p>}
      {(next || notYet > 0 || d.capped) && (
        <p className="small">
          {next && (
            <button type="button" className="btn" onClick={() => setUpTo(next.step)}>
              Show more: {next.label} ({next.nodes === 1 ? "1 more" : `${next.nodes} more`})
            </button>
          )}
          {notYet > 0 && <span className="muted"> and {notYet} more not shown yet</span>}
          {d.capped && <span className="muted"> · more than 200 links: search or Cypher on the Graph page narrows them</span>}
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
