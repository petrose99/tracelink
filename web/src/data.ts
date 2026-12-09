import { asHeader, roleRefusal, workingLabel } from "./staff";
import type { Lane, Lever, RelId } from "./checks";
import { isStaticSite, relateCall, relateHealth } from "./relate/client";
import type { CloseBody, Closed } from "./closing";
import { letterAct, type LetterBody, type LetterEntry, type LetterState } from "./letterStage";

export type Demo = "ordinary" | "linkage";

/** One relationship check as the server describes it: its plain name, what it asks, and where it fired. */
export interface RelCheck {
  name: string;
  /** Why the pattern matters and the question it raises. */
  asks?: string;
  /** Lawful reasons to rule out first. */
  ruleOut?: string[];
  checkable: boolean;
  needs: string | null;
  filers?: number;
  groups?: number;
  onCases?: number;
}

export interface Meta {
  /** Always "synthetic": Norvale is a made-up world (NV- refs). */
  source: "synthetic";
  build?: string;
  label: string;
  filers: number;
  cases: number;
  demo: Partial<Record<Demo, string>>;
  /** The record-linkage demo (tracelink/match_demo.cypher): two register entries that may be one person. */
  linkageDemo?: { firm: string; a: string; b: string; aName: string; bWritten: string; weight: number } | null;
  /** R1–R9: names, questions and where each fired. */
  relChecks?: Partial<Record<RelId, RelCheck>>;
  /** Cases from the relationship checks, by routing status. */
  groups?: { cases: number; firms: number; status: Record<string, number> };
}

/** A case's routing status: asked this month ("slot") or waiting ("queued"). */
export type RelStatus = "slot" | "queued" | string;

export interface Row {
  ref: string;
  sector: string;
  top: RelId | null;
  topDetail: string | null;
  lever: Lever;
  demo: Demo | null;
  lane?: Lane | null;
  /** "group": a case on two or more firms (its ref is the member refs joined by +). */
  kind?: "firm" | "group";
  /** Relationship checks that fired on this row. */
  rel?: RelId[];
  members?: string[];
  addressee?: string | null;
  relStatus?: RelStatus;
  relPos?: number;
  /** pd1: the part the case opens in (from its checks' routes), and the checks that send it to Prepare. */
  relPart?: "prepare" | "decide";
  relPrepare?: string[];
}

export interface ProofRef {
  /** Always "synthetic world". */
  f: string;
  /** The record's kind. */
  s: string;
  r: number | null;
  /** Period or date. */
  p: string | null;
  /** Column, (unused) and value. */
  c: [string, string | null, string | number | null][];
  /** The record's id in the graph: a node id, or the source key of a link. */
  rec?: string;
}

export interface Hit {
  id: RelId;
  value: number | null;
  atStake: number;
  detail: string | null;
  lawful: string | null;
  claim: string | null;
  calc: string | null;
  refsTotal: number;
  refs: ProofRef[];
  /** "Show the Cypher": the check file as written, its params, and the same query narrowed to this finding with the
   * params written in (runs as typed in the Cypher box or the relate CLI). */
  cypher?: HitCypher;
}

export interface HitCypher {
  file: string;
  text: string;
  params: Record<string, string | number>;
  run: string;
}

export interface CaseFile {
  ref: string;
  /** A firm case: the firm's name in the register. */
  name?: string | null;
  /** The case's firms and every party its records name, by id: the names the drawing shows. */
  names?: Record<string, string>;
  sector: string;
  lever: Lever;
  top?: RelId | null;
  why: string;
  demo: Demo | null;
  hits: Hit[];
  lane?: Lane | null;
  kind?: "firm" | "group";
  rel?: RelId[];
  /** A firm: the group cases it is in. */
  groups?: string[];
  /** A group case: its members, with the amount each has on the pattern. */
  members?: { ref: string; amount: number; addressee: boolean }[];
  addressee?: string | null;
  relStatus?: RelStatus;
  relPos?: number;
  /** How the case was selected: "draw" = only here because a random draw picked it. */
  selectedBy?: "flagged" | "draw";
}

/** Case references: NV-T-000 (a Norvale firm), or a group of them joined by +. */
export const CASE_REF = /^NV-T-\d+(?:\+NV-T-\d+)*$/;
/** One firm's reference. */
export const FIRM_REF = /^NV-T-\d+$/;
/** What the case API takes. */
/** A firm or record reference, or a group case key (member refs joined by +). */
const API_REF = /^NV-[A-Za-z0-9_.:+-]{1,800}$/;

/** Thrown when the export is not there: the app then says how to load it. */
export class NoData extends Error {}

/** On the static site a '+' in a group reference is '_' in file names (tracelink/site.py). */
const staticName = (path: string) => path.replace(/%2B|\+/gi, "_");

async function get<T>(path: string): Promise<T> {
  const res = await fetch(`data/${isStaticSite ? staticName(path) : path}`, { cache: "no-cache" });
  if (res.status === 404) throw new NoData(path);
  if (!res.ok) throw new Error(`${path}: ${res.status}`);
  const type = res.headers.get("content-type") ?? "";
  if (!type.includes("json")) throw new NoData(path);   // a dev server answers a missing file with the page itself
  return (await res.json()) as T;
}

let metaP: Promise<Meta> | null = null;
let rowsP: Promise<Row[]> | null = null;
const caseP = new Map<string, Promise<CaseFile>>();

export const loadMeta = () => (metaP ??= get<Meta>("meta.json"));
export const loadRows = () => (rowsP ??= get<Row[]>("worklist.json"));
export function loadCase(ref: string): Promise<CaseFile> {
  if (!CASE_REF.test(ref)) return Promise.reject(new Error("not a case reference"));
  let p = caseP.get(ref);
  if (!p) {
    p = get<CaseFile>(`cases/${encodeURIComponent(ref)}.json`);
    caseP.set(ref, p);
  }
  return p;
}

/* ---------- The read-only graph API ----------
 * server.py serves /api on 127.0.0.1 from the office store, opened read-only. The browser never reaches the store and
 * cannot choose it. A missing API is "not connected", never an error page. */

export type GraphMode = "real" | "demo";

export interface GraphHealth {
  mode: GraphMode;
  world?: string;
  graph: { loadedAt?: string; commit?: string; families?: string[] } | null;
  /** The office store's size and how long the nine checks took when the server started. */
  relate?: { nodes: number; relationships: number; checks: number; checksMs: number };
  /** Case files pulled from the office store into Relate: total and how many are sealed. */
  caseFiles?: { total: number; sealed: number };
  /** How the case agent runs: a model (with fallbacks when it is busy) or offline from the checks. */
  agent?: AgentInfo;
  /** The office store that built the worklist: the graph server (Neo4j) when it runs, else the demo file plays it. */
  office?: { engine: string; name: string; version: string | null; checksMs: number | null; same: boolean | null; note: string | null };
  /** Only on the static site: Relate loaded in this browser, and whether its own run of the checks gave the export's hits. */
  browser?: { loadMs: number; readyMs: number; hits: number; same: boolean };
}

/** `questions`: Ask's fixed questions in plain words (4zp); the model only picks among them. */
export interface AgentInfo { live: boolean; model: string | null; fallbacks: string[]; tools: string[]; questions?: string[] }

/** One record a briefing cites: a node's kind and values, or the register row behind a link. */
export interface BriefRecord {
  kind: string;
  values: Record<string, unknown>;
  link?: { type: string; from: string; fromName: string | null; to: string; toName: string | null };
}
export interface BriefFinding { text: string; refs: string[]; unknownRefs?: string[];
  /** 4zw: the check that fired (R4) and its name, shown as a label above the line; `context`: a link no check fired on. */
  check?: string; checkName?: string; context?: boolean }
/** A line of "What to ask the firm": the question, the documents to request, and the records it is about. */
export interface BriefAsk { question: string; documents: string[]; refs: string[] }
export type BriefSection = "findings" | "may_say" | "ask";
/** A line removed before the officer saw it: its part, and why (no record cited, or records not in the store). */
export type BriefDropped = Partial<BriefFinding & BriefAsk> & { refs: string[]; section: BriefSection; unknownRefs: string[]; reason: string; wrongFact?: boolean;
  /** Ask (4zp): the removed line was the answer's summary; it judged (fraud, evasion, …). */
  isSummary?: boolean; verdictWord?: boolean };
/** How many lines (claims) and facts (amounts, dates, payer → payee, register links, counts) were checked against the
 * records each line cites (agent/facts.py), and how many lines were kept. */
export interface BriefChecked { claims: number; facts: number; kept: number; query?: string }
/** A made-up claim citing real records with the wrong amount, removed by the same fact check: for "Check the brief's
 * sources" only, never part of the brief. */
export interface BriefDemo { text: string; refs: string[]; section: BriefSection; reason: string }
/** `POST /api/case/<ref>/brief`: the agent's briefing on one firm, in three parts. Every kept line cites records that
 * exist: what our records show, what the firm may say (possibilities), what to ask the firm. */
export interface Brief {
  ref: string; name?: string | null; question: string | null; summary: string;
  findings: BriefFinding[]; may_say?: BriefFinding[]; ask?: BriefAsk[]; dropped: BriefDropped[]; next_steps: string[];
  checked?: BriefChecked; demo?: BriefDemo | null;
  mode: "agent" | "offline"; model: string | null; tried: { model: string; error: string }[];
  steps: { tool: string; args: Record<string, unknown>; said?: string }[];
  note?: string;
  /** Ask (4zp): an AI draft (a lead to check, not a finding), with when it was answered; `notAnswered` when the records
   * do not answer the question (what is missing and the nearest fixed questions). Never part of the request. */
  answered?: boolean; label?: string; answeredAt?: string; missing?: string; notAnswered?: BriefNotAnswered; records: Record<string, BriefRecord>; seconds: number; kept: boolean;
  /** 4zm: `kept` true = the brief written at `keptAt`, shown again because the case copy has not changed since. */
  keptAt?: string; waitedSeconds?: number;
  /** Before every Brief me: records the office store added or changed since the case copy (4zu); null: no copy. */
  officeChanges?: { count: number; sealed: boolean } | null;
  /** Brief me walks a fixed list of steps (agent/procedures/brief.yaml); `run` is this run, `procedure` the steps. */
  run?: BriefRun; procedure?: BriefProcedure; trace?: { kept: boolean; file?: string; why?: string; writing?: BriefWriting };
}
/** 4zm: the page gives up on an agent call after this long (the server ends a run's model calls after 2 minutes and
 * a run waits at most 4 minutes for its turn), and says so with a Retry. */
export const AGENT_TIMEOUT_MS = 7 * 60 * 1000;
export const TIMED_OUT = "timed out";
export const TIMED_OUT_SAYS = "The agent did not answer in time. Nothing was changed; try again.";

/** `GET /api/agent/queue?ticket=`: what the agent is doing now and how many runs are ahead of this page's request. */
export interface AgentQueue { running: { kind: string; what: string; ref: string; seconds: number; mine: boolean } | null;
  waiting: number; ahead?: number | null }
export async function agentQueue(ticket: string): Promise<AgentQueue | null> {
  if (isStaticSite) return null;
  const r = await fetch(`api/agent/queue?ticket=${encodeURIComponent(ticket)}`, { cache: "no-store" }).catch(() => null);
  return r?.ok ? ((await r.json().catch(() => null)) as AgentQueue | null) : null;
}

export interface BriefNotAnswered { says: string; why: string; missing: string; suggest: string[] }
export interface BriefRunStep { step: string; kind: string; ms: number; read: string[]; summary: string; route?: { when: string; to: string };
  /** Ids read from the office store that are not in the case copy; cited ids pulled into the copy (4zr). */
  office?: string[]; pulled?: string[] }
/** Where Brief me read (4zr): the office store's engine, ids read outside the case copy, cited ids pulled into it. */
export interface BriefRunOffice { engine: string; outside: string[]; pulled: string[]; notFound: string[] }
/** 4zs: a text the agent delivered that breaks a writing rule, linked in Relate by (:AgentText)-[:BREAKS]->(:WritingRule). */
export interface WritingHit { text: string; section: string; index: number; rule: string; title: string; reason: string }
/** The writing check on one run: rule version and count, texts checked, the hits and the Cypher that found them. */
export interface BriefWriting { version: number; rules: number; texts: number; hits: WritingHit[]; query: string; most: string; alone?: boolean }
export interface BriefRunText { section: string; index: number; body: string }
/** What one agent run cost (4zm): model calls (answered, failed), tokens in and out, seconds waiting for models. */
export interface AgentUsage { calls: number; answered?: number; failed?: number; tokensIn: number; tokensOut: number;
  modelSeconds: number; firstAnswerSeconds?: number | null; models?: string[] }
export interface BriefRun { id: string; outcome: string; ms: number; model: string | null; modelCalls: number; usage?: AgentUsage; steps: BriefRunStep[]; office?: BriefRunOffice; texts?: BriefRunText[] }
export interface BriefProcedure {
  name: string; version: number;
  steps: { name: string; kind: "script" | "model" | "router" | "end"; label: string | null; does: string | null }[];
  /** The Cypher the walk asks Relate after every step, for the next one (4zt). */
  query?: string;
}
export type BriefResult = { ok: true; data: Brief } | { ok: false; message: string };

/** `GET /api/sources?ids=`: each cited id opened in the store (on the static site, in Relate in this browser). */
export interface SourceCheck { records: { id: string; found: boolean; kind: string | null }[]; ms: number; engine: string }

export async function checkSources(ids: string[]): Promise<{ ok: true; data: SourceCheck } | { ok: false; message: string }> {
  const list = [...new Set(ids)].slice(0, 200);
  if (isStaticSite) {
    const r = await relateCall("sources", [list]);
    return r.status === 200 ? { ok: true, data: r.body as unknown as SourceCheck }
      : { ok: false, message: String(r.body.error ?? "Relate in this browser did not answer.") };
  }
  const res = await fetch(`api/sources?ids=${list.map(encodeURIComponent).join(",")}`, { cache: "no-store" }).catch(() => null);
  const b = res ? ((await res.json().catch(() => null)) as (SourceCheck & { error?: string }) | null) : null;
  if (res?.ok && b) return { ok: true, data: b };
  return { ok: false, message: b?.error ?? "The server did not answer. Is python server.py running?" };
}

export async function loadBrief(ref: string, question?: string, signal?: AbortSignal,
  opt: { ticket?: string; again?: boolean } = {}): Promise<BriefResult> {
  if (!FIRM_REF.test(ref)) return { ok: false, message: "Briefings are for one firm (NV-T-nnn)." };
  if (isStaticSite) {
    if (question) return { ok: false, message: "Questions need the live agent: run python server.py with a model key (see the README)." };
    const r = await fetch(`data/api/brief/${encodeURIComponent(ref)}.json`, { cache: "no-cache", signal }).catch(() => null);
    const b = r?.ok ? ((await r.json().catch(() => null)) as Brief | null) : null;
    if (b?.run?.texts) {      // 4zs: the same writing check, on Relate in this browser
      const w = await relateCall("writing", [b.run.texts]).catch(() => null);
      if (w?.status === 200) b.trace = { ...(b.trace ?? { kept: false }), writing: w.body as unknown as BriefWriting };
    }
    return b ? { ok: true, data: b } : { ok: false, message: "This firm has no brief on the static site." };
  }
  let res: Response;
  try {
    res = await fetch(`api/case/${encodeURIComponent(ref)}/brief`, {
      method: "POST", cache: "no-store", signal,
      headers: { "Content-Type": "application/json", ...asHeader() },
      body: JSON.stringify({ ...(question ? { question } : {}), ...(opt.ticket ? { ticket: opt.ticket } : {}), ...(opt.again ? { again: true } : {}) }),
    });
  } catch {
    return { ok: false, message: signal?.aborted ? (signal.reason === TIMED_OUT ? TIMED_OUT_SAYS : "Stopped.") : "The server did not answer. Is python server.py running?" };
  }
  const b = (await res.json().catch(() => null)) as (Brief & { error?: string }) | null;
  if (res.ok && b) return { ok: true, data: b };
  return { ok: false, message: b?.error ?? `The server refused it (${res.status}).` };
}

export interface GraphRecords {
  kind: string;
  label: string;
  tax: string | null;
  count: number;
  /** yyyymm */
  first: number | null;
  last: number | null;
}

export interface GraphLink { rel: string; label: string; status: "observed" | "derived" | "possible" | string; count: number }

export interface GraphNode {
  /** null for a party not yet resolved to an entity. */
  id: string | null;
  kind: "entity" | "mention" | "question";
  hub: boolean;
  hubDegree: number | null;
  fired: boolean;
  strength: number;
  links: GraphLink[];
}

export interface GraphCase {
  mode: GraphMode;
  world?: string;
  ref: string;
  entity: string;
  personal: boolean;
  records: GraphRecords[];
  /** Checks that fired on this filer in the graph's own run (Cypher); null when the server holds no results. */
  fired: string[] | null;
  neighbours: { total: number; shown: number; more: number; limit: number; capped: boolean; nodes: GraphNode[] };
}

export type GraphAnswer<T> =
  | { state: "ok"; data: T }
  | { state: "absent"; mode?: GraphMode }   // the case is not in the graph
  | { state: "off" }                        // no API next to this page, or the graph is not answering
  | { state: "error"; message: string };

/** The static site answers the case API from files and the graph API from Relate in this browser (relate/worker.ts). */
async function staticApi<T>(path: string): Promise<GraphAnswer<T>> {
  const [route, query = ""] = path.split("?");
  const qs = new URLSearchParams(query);
  const g = /^graph\/(schema|search|node|expand|dealings)(?:\/(.+))?$/.exec(route);
  let reply: { status: number; body: Record<string, unknown> };
  if (route === "health") reply = await relateHealth();
  else if (g) {
    const id = g[2] ? decodeURIComponent(g[2]) : undefined;
    const args = g[1] === "search" ? [qs.get("q") ?? "", qs.get("limit")]
      : g[1] === "expand" ? [id, qs.get("type"), qs.get("family"), qs.get("dir") || "both", qs.get("limit")]
      : [id];
    reply = await relateCall(g[1], args);
  } else if (/^(case\/[^/]+(\/relationships|\/drawing)?|groups|group\/[^/]+)$/.test(route)) {
    let res: Response;
    try {
      res = await fetch(`data/api/${staticName(route)}.json`, { cache: "no-cache" });
    } catch {
      return { state: "off" };
    }
    if (res.status === 404) return { state: "absent", mode: "demo" };
    const type = res.headers.get("content-type") ?? "";
    if (!res.ok || !type.includes("json")) return { state: "off" };
    return { state: "ok", data: (await res.json()) as T };
  } else return { state: "off" };   // outcomes, saved views and export are not on the static site
  if (reply.status === 200) return { state: "ok", data: reply.body as T };
  if (reply.status === 404) return { state: "absent", mode: "demo" };
  if (reply.status === 503) return { state: "off" };
  return { state: "error", message: String(reply.body.error ?? reply.status) };
}

async function api<T>(path: string, signal?: AbortSignal): Promise<GraphAnswer<T>> {
  if (isStaticSite) return staticApi<T>(path);
  let res: Response;
  try {
    res = await fetch(`api/${path}`, { cache: "no-store", signal });
  } catch {
    return { state: "off" };
  }
  const type = res.headers.get("content-type") ?? "";
  if (!type.includes("json")) return { state: "off" };   // a static server answers /api with the page or its own 404
  const body = (await res.json().catch(() => null)) as (T & { error?: string; mode?: GraphMode }) | null;
  if (!body) return { state: "off" };
  if (res.ok) return { state: "ok", data: body };
  if (res.status === 404) return { state: "absent", mode: body.mode };
  if (res.status === 503) return { state: "off" };
  return { state: "error", message: body.error ?? `${res.status}` };
}

let healthP: Promise<GraphAnswer<GraphHealth>> | null = null;
const graphP = new Map<string, Promise<GraphAnswer<GraphCase>>>();

export const loadGraphHealth = () => (healthP ??= api<GraphHealth>("health"));
export function loadGraphCase(ref: string): Promise<GraphAnswer<GraphCase>> {
  if (!API_REF.test(ref)) return Promise.resolve({ state: "error", message: "not a case reference" });
  let p = graphP.get(ref);
  if (!p) {
    p = api<GraphCase>(`case/${encodeURIComponent(ref)}`);
    graphP.set(ref, p);
  }
  return p;
}

/* ---------- Relationships ----------
 * The group cases a firm is in, with each check's proof records, and the data each check reads. */

export interface RelSource { system: string; label: string; recordId: string; party: string | null; period: string | null; amount: number | null }
export interface RelProof { claim: string | null; calc: string | null; records: number; value: number; sources: RelSource[] }
export interface RelGroup {
  key: string | null;
  checks: { id: string; name: string; proof?: RelProof | null }[];
  lead: string;
  addressee: string | null;
  nMembers: number;
  members: { id: string | null; amount: number; addressee: boolean }[];
  status: string;
  statusLabel: string;
  slot: boolean;
  drawn: boolean;
  position: number;
  reason: string | null;
  outcomes?: { code: string; rcheck: string | null; reason: string | null; source: string | null; load: number; closedOn: string | null; daysToClear: number | null; wrongContact: boolean }[];
}
export interface RelQuestion {
  id: string;
  other: string | null;
  model: string;
  rank: number;
  question: string | null;
  askedOf: string | null;
  recordReasons: string[] | null;
  pickable: boolean;
  status: string;
  statusLabel: string;
  deskReview: boolean;
  retainUntil: string;
}
export interface RelMatch { id: string; names: [string, string] | null; model: string; rank: number; state: string; records: string[]; onRegister: string | null; reason: string }
export interface RelGap { id: string; name: string; checkable: boolean; needs: { source: string; label: string; held: boolean }[] }
export interface CaseRelationships { mode: GraphMode; world?: string; ref: string; groups: RelGroup[]; questions: RelQuestion[]; matches: RelMatch[]; dataGaps: RelGap[] }

const relP = new Map<string, Promise<GraphAnswer<CaseRelationships>>>();
let groupsP: Promise<GraphAnswer<{ mode: GraphMode; world?: string; groups: RelGroup[] }>> | null = null;

export function loadRelationships(ref: string): Promise<GraphAnswer<CaseRelationships>> {
  if (!API_REF.test(ref)) return Promise.resolve({ state: "error", message: "not a case reference" });
  let p = relP.get(ref);
  if (!p) {
    p = api<CaseRelationships>(`case/${encodeURIComponent(ref)}/relationships`);
    relP.set(ref, p);
  }
  return p;
}
export const loadGroups = () => (groupsP ??= api<{ mode: GraphMode; world?: string; groups: RelGroup[] }>("groups"));

/* ---------- The Relationships drawing ----------
 * /api/case/<ref>/drawing: the case's direct neighbours, built by the API from fixed Cypher; the browser only draws it.
 * Shared accounts, addresses, directors, foreign parties and clearing agents are dots (Graph Interaction Rule 2); every
 * line carries the record ids behind it; `step` 0 is the closest ≤ 25 dots, then one source
 * family per "Show more" step. Shape in tracelink/drawing.py. */

export type DrawKind = "firm" | "person" | "account" | "address" | "agent" | "foreign" | "party";
export interface DrawNode {
  key: string;
  kind: DrawKind;
  label: string | null;
  ref: string | null;
  seed: boolean;
  family: string | null;
  hub: boolean;
  /** For a shared thing: how many other taxpayers it touches (a hub's count is its client count). */
  count: number | null;
  group: string[];
  fired: boolean;
  /** A group case's drawing: the member the information request goes to (4zk). */
  asked?: boolean;
  country?: string;
  /** A graph node whose label the drawing has no kind for ("VatReturn"): drawn as its own kind, with its own colour. */
  glabel?: string;
  step: number;
  /** false: the graph API does not open this dot, so there are no counts, no
   * expand menu and no "Look for more links". Sent by the API with each dot; absent on older answers = it opens. */
  expandable?: boolean;
}
export interface DrawQuestion { id: string; question: string | null; recordReasons: string[] | null; statusLabel: string; askedOf: string | null; model: string }
export interface DrawEdge {
  key: string;
  from: string;
  to: string;
  label: string;
  phrase: string;
  status: "record" | "possible";
  family: string;
  n: number;
  total: number | null;
  records: string[];
  question: DrawQuestion | null;
  step: number;
  /** false: the link has no direction (a check drawn between two firms); the line gets no arrowhead (4zx2). */
  directed?: boolean;
  /** Time on the line (graph API contract, docs/wayfinder-reports/147/graph-api-neo4j.md): `event` (date or dates),
   * `period`, `state` (validFrom..validTo, null = still open) or `none`. Optional: older servers send none. */
  dateKind?: DateKind | null;
  date?: string | null;
  dates?: { first: string | null; last: string | null } | null;
  validFrom?: string | null;
  validTo?: string | null;
  /** A return's or schedule's period ("2025-03", "2024Q1"), from the graph API. */
  period?: string | null;
  /** Summed lines (Pays, Invoices) from the graph API: records per month, oldest first (`total` is demo only). */
  byMonth?: { month: string; n: number; total?: number }[] | null;
}
export type DateKind = "event" | "period" | "state" | "none";
export interface Drawing {
  mode: GraphMode;
  world?: string;
  ref: string;
  seed: string;
  nodes: DrawNode[];
  edges: DrawEdge[];
  steps: { step: number; family: string | null; label: string; nodes: number }[];
  total: number;
  capped: boolean;
  /** A group case's drawing (4zk): every member's dot key (the one asked first) and the dots that link two or more. */
  members?: string[];
  linking?: string[];
  /** The graph's build stamp. */
  dataAsAt?: string | null;
  period?: string | null;
}

/* ---------- The Neo4j-style graph API
 * Read-only: search, one node, expand and the legend. The drawing uses `expand` for a double-click and falls back to
 * its own answer when a call fails (graphSource.ts). */

/** `expandable`: an expand gives neighbours (never a hub). `opens`: the API answers /graph/node and /graph/expand for this
 * id at all. Older servers leave `opens` out. */
export interface GNode { id: string; labels: string[]; kind: string; caption: string; properties: Record<string, unknown>; expandable: boolean; hub: boolean; opens?: boolean; degree?: number }
export interface GRel {
  id: string; type: string; caption: string; family: string; status: "observed" | "derived" | "matched" | "possible";
  start: string; end: string; dateKind: DateKind | null; date: string | null; dates: { first: string | null; last: string | null } | null;
  validFrom: string | null; validTo: string | null; period: string | null; dateBasis: string | null; properties: Record<string, unknown>;
  byMonth?: { month: string; n: number; total?: number }[]; byMonthCapped?: boolean;
}
export interface GExpand {
  node: GNode; nodes: GNode[]; relationships: GRel[]; total: number; shown: number; more: number; limit: number;
  capped: boolean; state: "ok" | "empty" | "hub"; refused?: string; dataAsAt?: string | null;
}
export interface GNodeInfo {
  node: GNode; available: { type: string; direction: "out" | "in"; family: string; caption: string; count: number }[];
  byFamily: Record<string, number>; neighbourCount: number; dataAsAt?: string | null; spellings?: GSpelling[];
}
export type ExpandDir = "out" | "in" | "both";
export interface ExpandFilter { type?: string; family?: string; dir?: ExpandDir; limit?: number }
export const loadExpand = (id: string, q: ExpandFilter = {}) => {
  const p = new URLSearchParams();
  if (q.type) p.set("type", q.type);
  if (q.family) p.set("family", q.family);
  if (q.dir && q.dir !== "both") p.set("dir", q.dir);
  p.set("limit", String(q.limit ?? 25));
  return api<GExpand>(`graph/expand/${encodeURIComponent(id)}?${p}`);
};
const nodeInfoP = new Map<string, Promise<GraphAnswer<GNodeInfo>>>();
/** `GET /api/graph/node/<id>`: the node and its expand menu (counts per type, direction and family). Only answers are
 * kept: a failed call is asked again next time. */
export function loadNodeInfo(id: string): Promise<GraphAnswer<GNodeInfo>> {
  let p = nodeInfoP.get(id);
  if (!p) {
    p = api<GNodeInfo>(`graph/node/${encodeURIComponent(id)}`);
    nodeInfoP.set(id, p);
    p.then((a) => { if (a.state !== "ok") nodeInfoP.delete(id); });
  }
  return p;
}

/** `GET /api/graph/schema`: the legend. While the server is still counting it answers 202 `{ready: false, retryAfter}`. */
export interface GSchema {
  ready: boolean; retryAfter?: number; dataAsAt?: string | null;
  labels?: { label: string; count: number; caption?: string | null; layer?: boolean; hub?: boolean }[];
  relationshipTypes?: { type: string; count: number; caption?: string | null; expand?: boolean }[];
  timeRange?: { dateFrom: string | null; dateTo: string | null } | null;
  /** Which source families hold any line (step 15); absent on older servers. */
  families?: { family: string; links: number; loaded: boolean }[];
  /** Which store Explore reads (4zx0): "Office store · Neo4j" or "Demo file"; absent on the static site. */
  store?: string;
}
let schemaP: Promise<GraphAnswer<GSchema>> | null = null;
export function loadSchema(): Promise<GraphAnswer<GSchema>> {
  if (!schemaP) {
    const p = api<GSchema>("graph/schema");
    schemaP = p;
    p.then((a) => { if (a.state !== "ok" || !a.data.ready) schemaP = null; });   // keep only a finished legend
  }
  return schemaP;
}

/** `GET /api/graph/search?q=&limit=`: the search bar. Prefix match on ids and name words (demo), case references
 * . No reason field. */
/** One firm, many spellings (tracelink/names.py): a name as one source system writes it, and why it is this party's. */
export interface GSpelling { text: string; where: string; records: string[]; count: number; why: string }
export interface GSameName { other: string; otherName: string; shares: string[]; why: string }
export interface GSearch {
  q: string; accepts?: string;
  results: (GNode & { matched?: "id" | "name" | "ref" | "spelling"; foundAs?: GSpelling; sameName?: GSameName[] })[];
  total: number; shown: number; capped: boolean; state: "ok" | "empty";
}
export const searchGraph = (q: string, signal?: AbortSignal, limit = 10) =>
  api<GSearch>(`graph/search?${new URLSearchParams({ q, limit: String(limit) })}`, signal);

const drawP = new Map<string, Promise<GraphAnswer<Drawing>>>();
export function loadDrawing(ref: string): Promise<GraphAnswer<Drawing>> {
  if (!API_REF.test(ref)) return Promise.resolve({ state: "error", message: "not a case reference" });
  let p = drawP.get(ref);
  if (!p) {
    p = api<Drawing>(`case/${encodeURIComponent(ref)}/drawing`);
    drawP.set(ref, p);
  }
  return p;
}

/* ---------- The outcomes ledger ----------
 * What the officer found for a check that fired or a line of the drawing: kept beside the API, never in the graph.
 * GET reads the latest outcome per subject; the one POST records an outcome (JSON, header X-Tracelink-Write: 1). The
 * officer is set by the server, never here. Nothing is edited or deleted: a later outcome supersedes for reading. */

export type OutcomeCode = "confirmed" | "explained" | "not_found" | "no_reply" | "could_not_check";
export type OutcomeSource = "bank" | "registry" | "customs" | "returns" | "documents";
/** code → [needs a reason, needs a source]. */
export const OUTCOME_CODES: { code: OutcomeCode; label: string; reason: boolean; source: boolean }[] = [
  { code: "confirmed", label: "Confirmed", reason: false, source: true },
  { code: "explained", label: "Explained", reason: true, source: true },
  { code: "not_found", label: "Not found", reason: false, source: true },
  { code: "no_reply", label: "No reply", reason: false, source: false },
  { code: "could_not_check", label: "Could not check", reason: true, source: false },
];
export const OUTCOME_SOURCES: { source: OutcomeSource; label: string }[] = [
  { source: "bank", label: "Bank records" },
  { source: "registry", label: "Company register" },
  { source: "customs", label: "Customs" },
  { source: "returns", label: "Tax returns" },
  { source: "documents", label: "Taxpayer's documents" },
];
export interface Outcome {
  id: number;
  kind: "check" | "link";
  subject: string;
  code: OutcomeCode;
  codeLabel: string;
  reason: string | null;
  sources: OutcomeSource[];
  checked: string;
  recordedAt: string;
  officer: string;
  selected: "flagged" | "draw";
  /** A seeded script's simulated answer (demo worlds only). */
  scripted: boolean;
  /** How many earlier outcomes on the same subject this one replaced. */
  earlier: number;
}
export interface CaseOutcomes { mode: GraphMode; world?: string; ref: string; ledger: boolean; officer?: string; outcomes: Outcome[] }
export interface NewOutcome {
  kind: "check" | "link";
  subject: string;
  code: OutcomeCode;
  reason: string | null;
  sources: OutcomeSource[];
  checked: string;
  selected: "flagged" | "draw";
}

const OUT_REF = API_REF;
/** Never cached: an outcome recorded on one card is read back on the others. */
export function loadOutcomes(ref: string): Promise<GraphAnswer<CaseOutcomes>> {
  if (!OUT_REF.test(ref)) return Promise.resolve({ state: "error", message: "not a case reference" });
  return api<CaseOutcomes>(`case/${encodeURIComponent(ref)}/outcomes`);
}

export async function recordOutcome(ref: string, o: NewOutcome): Promise<{ ok: true; data: CaseOutcomes } | { ok: false; message: string }> {
  if (!OUT_REF.test(ref)) return { ok: false, message: "not a case reference" };
  let res: Response;
  try {
    res = await fetch(`api/case/${encodeURIComponent(ref)}/outcomes`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Tracelink-Write": "1" },
      body: JSON.stringify(o),
      cache: "no-store",
    });
  } catch {
    return { ok: false, message: "the server did not answer, so nothing was recorded" };
  }
  const body = (await res.json().catch(() => null)) as (CaseOutcomes & { error?: string }) | null;
  if (res.ok && body) return { ok: true, data: body };
  return { ok: false, message: body?.error ?? `the server refused it (${res.status})` };
}

/** Today in the officer's own time zone, yyyy-mm-dd. */
export function today(): string {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

/* ---------- Saved views and export ----------
 * Writes carry `X-Tracelink-Write: 1` and JSON; the officer is the server's, never a browser field. Exports may answer
 * 403 `exportsOff`. */

export interface ViewSummary {
  id: string; name: string; owner: string; mine: boolean; shared: boolean; readOnly: boolean; caseRef: string | null;
  nodeCount: number; relationshipCount: number; dataAsAt: string | null; version: number; copiedFrom: string | null;
  createdAt: string; updatedAt: string;
}
export interface ViewContent {
  caseRef?: string | null; nodes?: string[]; relationships?: string[]; positions?: Record<string, [number, number]>;
  pinned?: string[]; hidden?: string[]; style?: { rules: Record<string, unknown>[] } | null; filters?: Record<string, unknown> | null;
  timeRanges?: { from?: string; to?: string }[]; layout?: string | null; seed?: unknown; dataAsAt?: string | null;
}
export type SavedView = ViewSummary & ViewContent;
export type Written<T> = { ok: true; data: T } | { ok: false; status: number; message: string; off?: boolean };

async function send<T>(method: "POST" | "PATCH" | "DELETE", path: string, body?: unknown): Promise<Written<T>> {
  if (isStaticSite) return { ok: false, status: 503, message: "the static demo saves nothing", off: true };
  let res: Response;
  try {
    res = await fetch(`api/${path}`, {
      method, cache: "no-store",
      headers: body === undefined ? { "X-Tracelink-Write": "1" } : { "Content-Type": "application/json", "X-Tracelink-Write": "1" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    return { ok: false, status: 0, message: "the server did not answer, so nothing was saved" };
  }
  const b = (await res.json().catch(() => null)) as (T & { error?: string; problems?: string[]; exportsOff?: boolean }) | null;
  if (res.ok && b) return { ok: true, data: b };
  const why = b?.problems?.length ? `${b.error ?? "refused"}: ${b.problems.join("; ")}` : b?.error ?? `the server refused it (${res.status})`;
  return { ok: false, status: res.status, message: why, off: !!b?.exportsOff };
}

export const listViews = () => api<{ views: ViewSummary[]; officer?: string; mode?: GraphMode }>("views");
export const openView = (id: string) => api<{ view: SavedView }>(`views/${encodeURIComponent(id)}`);
export const createView = (v: ViewContent & { name: string }) => send<{ view: SavedView }>("POST", "views", v);
export const deleteView = (id: string) => send<{ deleted: string }>("DELETE", `views/${encodeURIComponent(id)}`);

export type ExportShape = "graph" | "nodes" | "relationships";
export interface ExportSel { nodes: string[]; relationships: string[] }
export interface ExportColumns {
  shapes: Record<ExportShape, { file: string; columns: string[]; rows: number; available: boolean }>;
  missing: number; dataAsAt?: string | null;
}
export const exportColumns = (sel: ExportSel) => send<ExportColumns>("POST", "graph/export/columns", sel);
/** The CSV itself, as a file to save. The server rebuilds the rows and logs the export. */
export async function exportCsv(shape: ExportShape, sel: ExportSel):
  Promise<{ ok: true; blob: Blob; file: string; rows: number; missing: number; id: string | null } | { ok: false; message: string }> {
  if (isStaticSite) return { ok: false, message: "the static demo has no export" };
  let res: Response;
  try {
    res = await fetch("api/graph/export", {
      method: "POST", cache: "no-store",
      headers: { "Content-Type": "application/json", "X-Tracelink-Write": "1" },
      body: JSON.stringify({ shape, ...sel }),
    });
  } catch {
    return { ok: false, message: "the server did not answer" };
  }
  if (!res.ok) {
    const b = (await res.json().catch(() => null)) as { error?: string } | null;
    return { ok: false, message: b?.error ?? `the server refused it (${res.status})` };
  }
  const file = /filename="?([^";]+)"?/.exec(res.headers.get("content-disposition") ?? "")?.[1] ?? `${shape}-export.csv`;
  return {
    ok: true, blob: await res.blob(), file, rows: Number(res.headers.get("x-tracelink-export-rows") ?? 0),
    missing: Number(res.headers.get("x-tracelink-export-missing") ?? 0), id: res.headers.get("x-tracelink-export-id"),
  };
}

/* ---------- The Cypher box (demo only; deploy/nornicdb/cypherbox.py, POST /api/graph/cypher) ----------
 * The analyst's own Cypher, read-only as the NornicDB viewer, 10 s, first 500 rows. Graph values come back as the same
 * nodes and relationships as an expand; anything else as a table. */
export interface CypherAnswer {
  nodes: GNode[]; relationships: GRel[]; columns: string[]; rows: unknown[][]; table: boolean; graph: boolean;
  shown: number; more: boolean; cap: number; ms: number; notes: string[];
  dropped: { nodes: number; relationships: number }; capped: boolean;
  store?: string;
}
export type CypherResult = { ok: true; data: CypherAnswer } | { ok: false; message: string; refused?: string; detail?: string };

export async function runCypher(query: string, signal?: AbortSignal): Promise<CypherResult> {
  if (isStaticSite) {
    const r = await relateCall("cypher", [query]);
    if (signal?.aborted) return { ok: false, message: "Stopped." };
    if (r.status === 200) return { ok: true, data: r.body as unknown as CypherAnswer };
    const b = r.body as { error?: string; refused?: string; detail?: string };
    return { ok: false, message: b.error ?? `Relate refused it (${r.status}).`, refused: b.refused, detail: b.detail };
  }
  let res: Response;
  try {
    res = await fetch("api/graph/cypher", {
      method: "POST", cache: "no-store", signal,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query }),
    });
  } catch {
    return { ok: false, message: signal?.aborted ? "Stopped." : "The server did not answer." };
  }
  const b = (await res.json().catch(() => null)) as (CypherAnswer & { error?: string; refused?: string; detail?: string }) | null;
  if (res.ok && b) return { ok: true, data: b };
  return { ok: false, message: b?.error ?? `The server refused it (${res.status}).`, refused: b?.refused, detail: b?.detail };
}

/* ---------- Who else does this party deal with? (4u) ----------
 * From a director, clearing agent, address, party abroad or bank account: every taxpayer it connects to, how, and the
 * record ids behind each tie (graphapi.py Explorer.dealings; on the static site Relate in this browser answers). */
export interface DealWay { how: string; caption: string; records: string[]; count: number; more: number; amount: number | null }
export interface DealFirm { id: string; name: string; ways: DealWay[]; records: number; case?: string | null }
export interface Dealings { node: GNode; this: string; firms: DealFirm[]; total: number; shown: number; capped: boolean; state: "ok" | "empty" }
export const DEAL_KINDS: ReadonlySet<DrawKind> = new Set<DrawKind>(["person", "address", "account", "agent", "foreign"]);
const dealP = new Map<string, Promise<GraphAnswer<Dealings>>>();
export function loadDealings(id: string): Promise<GraphAnswer<Dealings>> {
  let p = dealP.get(id);
  if (!p) {
    p = api<Dealings>(`graph/dealings/${encodeURIComponent(id)}`);
    dealP.set(id, p);
    p.then((a) => { if (a.state !== "ok") dealP.delete(id); });
  }
  return p;
}
/** firm id → the worklist case it is on (the first, in worklist order). The same rule as tracelink/cases.py case_of. */
export async function caseIndex(): Promise<Map<string, string>> {
  const rows = await loadRows();
  const m = new Map<string, string>();
  for (const r of rows) for (const f of r.ref.split("+")) if (!m.has(f)) m.set(f, r.ref);
  return m;
}

/** The case's own working copy: a Relate file under cases/ on the server, an in-memory Relate graph in the browser
 * on the static site (tracelink/casecopy.py, relate/casecopy.ts). */
export interface CaseCopy {
  ref: string;
  state: "none" | "open" | "sealed";
  file: string | null;
  inBrowser?: boolean;
  /** sh1 part 9: on the static site, a case the site build closed and sealed (data/demo-state.json), read-only. */
  shipped?: boolean;
  source?: string;
  copiedAt?: string;
  firms?: string[];
  why?: { peers: string[]; register: string[]; payments: string[] };
  records?: number;
  links?: number;
  readMs?: number;
  writeMs?: number;
  check?: { findings: number; same: boolean; checks: string[] };
  /** Entries outside the two steps that a record match reached, copied in with their firms (4zu). */
  matchedIn?: string[];
  /** "relate pull" when Relate's own CLI copied the records out of the office's Neo4j (4zx); absent: our Bolt code. */
  copiedWith?: string;
  /** Why `relate pull` was tried and did not work, so our Bolt code made the copy. */
  pullFailed?: string;
  /** The version of Tracelink's model Relate holds this file to (tm1); null with modelProblem when it could not be stored. */
  model?: string | null;
  modelProblem?: string | null;
  /** "demo setup" when tracelink/demo_state.py made this copy (sh1 part 8), never an officer's work. */
  madeBy?: string | null;
  seal?: { sha256: string | null; exportSha256: string; sealSha256?: string; export: string; nodes: number; relationships: number; sealedAt: string; outcome?: Closed; letter?: LetterState & { line: string }; decisions?: SealDecision[] };
  /** Just closed (POST close): the ledger's close line. */
  closed?: Closed;
  /** ro2: the review this copy is (2 and on after "Open a second review"; absent for the first) and the sealed review
   * it follows: who opened it, when and why (the re-check line). */
  review?: number;
  reopened?: Reopened | null;
}
export interface Reopened {
  case: string; review: number; at: string; officer: string; why: string | null; amendments: string[];
  after: { review: number; file: string; seal: string; sealSha256: string | null; sealedAt: string | null; outcome?: Closed | null };
}
/** One decision kept in the seal (sh1 part 6): a suggestion accepted or rejected, or a letter step. */
export interface SealDecision {
  decision: string; at: string; officer?: string; kind?: string; type?: string | null; a?: string; b?: string; aName?: string; bName?: string;
  reason?: string; step?: string; due?: string; line?: string;
  /** pd1: a move between the parts (decision "part"). */
  action?: string; from?: string; to?: string; wrong?: string; why?: string[];
}
export type CopyAction = "status" | "open" | "seal";
export type CopyResult = { ok: true; data: CaseCopy } | { ok: false; message: string };

// ---------- the demo's starting state on the static site (sh1 part 9, showcase-ux.md §6) ----------

/** What the site build's run of the demo setup left (tracelink/site.py `demo_state`): the closed cases' copy status,
 * letter and closed row, and for each sealed case where its plain export and seal are shipped. Read-only. */
export interface ShippedDemo {
  madeBy: string; at: string; commit: string | null; batchDated: string; steps: string[];
  closed: Record<string, ClosedRow>; copies: Record<string, CaseCopy>; letters: Record<string, LetterState>;
  sealed: Record<string, { export: string; seal: string; exportSha256: string; sameChecks: boolean;
    found: { check: string; title: string; members: string[]; value: number }[]; names: Record<string, string> }>;
}
let shippedP: Promise<ShippedDemo | null> | null = null;
/** data/demo-state.json on the static site (null on the server, or a site built without it). */
export function shippedDemo(): Promise<ShippedDemo | null> {
  if (!isStaticSite) return Promise.resolve(null);
  shippedP ??= fetch("data/demo-state.json", { cache: "no-cache" })
    .then((r) => (r.ok ? (r.json() as Promise<ShippedDemo>) : null)).catch(() => null);
  return shippedP;
}

export async function caseCopy(ref: string, action: CopyAction): Promise<CopyResult> {
  if (!FIRM_REF.test(ref)) return { ok: false, message: "Case copies are for one firm (NV-T-nnn)." };
  if (isStaticSite) {
    const shipped = (await shippedDemo())?.copies[ref];
    if (shipped) return { ok: true, data: shipped };     // closed and sealed when the site was built: nothing to open
    const r = await relateCall({ status: "copy", open: "copyOpen", seal: "copySeal" }[action], [ref]);
    return r.status === 200 ? { ok: true, data: r.body as unknown as CaseCopy } : { ok: false, message: String(r.body.error ?? r.status) };
  }
  let res: Response;
  try {
    const path = `api/case/${encodeURIComponent(ref)}/${action === "seal" ? "seal" : "copy"}`;
    res = action === "status"
      ? await fetch(path, { cache: "no-store" })
      : await fetch(path, { method: "POST", cache: "no-store", headers: { "Content-Type": "application/json" }, body: "{}" });
  } catch {
    return { ok: false, message: "The server did not answer. Is python server.py running?" };
  }
  const b = (await res.json().catch(() => null)) as (CaseCopy & { error?: string }) | null;
  if (res.ok && b) return { ok: true, data: b };
  return { ok: false, message: b?.error ?? `The server refused it (${res.status}).` };
}

// ---------- closing a case (step 4zv): one action records the outcome and seals the copy ----------

const CLOSED_KEY = "tracelink.closedCases";
/** On the static site the closed cases are kept in this browser's local storage, as the ledger is. */
export function localClosed(): Record<string, Closed> {
  try { return JSON.parse(localStorage.getItem(CLOSED_KEY) ?? "{}") as Record<string, Closed>; } catch { return {}; }
}
/** A case was closed on this page: the rest of the page (brief, suggestions, worklist) looks again. */
export const CASE_CLOSED = "tracelink:case-closed";

/** `POST /api/case/<ref>/close`: outcome, one-line reason, letter sent or not, a note on each suggestion left open. */
export async function closeCase(ref: string, body: CloseBody, hasLetter = false): Promise<CopyResult> {
  if (isStaticSite) {
    const no = roleRefusal("close");
    if (no) return { ok: false, message: no };
    const r = await relateCall("copyClose", [ref, { ...body, officer: workingLabel(), letter: hasLetter ? localLetters()[ref] ?? { state: "draft" } : null }]);
    if (r.status !== 200) return { ok: false, message: String(r.body.error ?? r.status) };
    const d = r.body as unknown as CaseCopy;
    if (d.closed) localStorage.setItem(CLOSED_KEY, JSON.stringify({ ...localClosed(), [ref]: d.closed }));
    window.dispatchEvent(new CustomEvent(CASE_CLOSED, { detail: ref }));
    return { ok: true, data: d };
  }
  const res = await fetch(`api/case/${encodeURIComponent(ref)}/close`, { method: "POST", cache: "no-store", headers: { "Content-Type": "application/json", ...asHeader() }, body: JSON.stringify(body) }).catch(() => null);
  const b = res ? ((await res.json().catch(() => null)) as (CaseCopy & { error?: string }) | null) : null;
  if (res?.ok && b) { window.dispatchEvent(new CustomEvent(CASE_CLOSED, { detail: ref })); return { ok: true, data: b }; }
  return { ok: false, message: b?.error ?? "The server did not answer. Is python server.py running?" };
}

// ---------- the information request's letter stage (4zv part 2): signed off, changed, marked sent ----------

const LETTER_KEY = "tracelink.letters";
const LETTER_LOG = "tracelink.letterLog";
/** On the static site each case's letter is kept in this browser's local storage, as the ledger is. */
export function localLetters(): Record<string, LetterState> {
  try { return JSON.parse(localStorage.getItem(LETTER_KEY) ?? "{}") as Record<string, LetterState>; } catch { return {}; }
}
export type LetterResult = { ok: true; data: LetterState & { entry?: LetterEntry } } | { ok: false; message: string };

/** `GET /api/case/<ref>/letter`: the letter on the case (draft, signed off, sent). */
export async function caseLetter(ref: string): Promise<LetterResult> {
  if (isStaticSite) {
    const shipped = (await shippedDemo())?.letters[ref];
    if (shipped) return { ok: true, data: { ...shipped, sealed: true } };
    const cur = localLetters()[ref] ?? { state: "draft" };
    return { ok: true, data: { ...cur, sealed: !!localClosed()[ref], inBrowser: true } };
  }
  const res = await fetch(`api/case/${encodeURIComponent(ref)}/letter`, { cache: "no-store" }).catch(() => null);
  const b = res ? ((await res.json().catch(() => null)) as (LetterState & { error?: string }) | null) : null;
  return res?.ok && b ? { ok: true, data: b } : { ok: false, message: b?.error ?? "The server did not answer. Is python server.py running?" };
}

/** `POST /api/case/<ref>/letter {action, ...}`: sign the letter off, open it for a change, mark it sent, or a step of
 * the second look (ask a colleague, their look, "No second look"). */
export async function letterStep(ref: string, body: LetterBody): Promise<LetterResult> {
  if (isStaticSite) {
    const no = body.action === "look" ? null : roleRefusal("letter");
    if (no) return { ok: false, message: no };
    if (body.action !== "look") body = { ...body, officer: workingLabel() };
    if (localClosed()[ref] || (await shippedDemo())?.copies[ref]) return { ok: false, message: "this case is closed and sealed; its letter cannot change" };
    try {
      // The second-look rule reads the case's suggestions (one the signer accepted themselves asks for a look).
      const g = body.action === "signoff" ? await caseGuesses(ref) : null;
      const [st, entry] = await letterAct(ref, localLetters()[ref] ?? { state: "draft" }, body, g?.ok ? g.data.guesses : []);
      localStorage.setItem(LETTER_KEY, JSON.stringify({ ...localLetters(), [ref]: st }));
      let log: LetterEntry[] = [];
      try { log = JSON.parse(localStorage.getItem(LETTER_LOG) ?? "[]") as LetterEntry[]; } catch { /* a broken log starts again */ }
      localStorage.setItem(LETTER_LOG, JSON.stringify([...log, entry]));
      return { ok: true, data: { ...st, entry, inBrowser: true } };
    } catch (e) { return { ok: false, message: (e as Error).message }; }
  }
  const res = await fetch(`api/case/${encodeURIComponent(ref)}/letter`, { method: "POST", cache: "no-store", headers: { "Content-Type": "application/json", ...asHeader() }, body: JSON.stringify(body) }).catch(() => null);
  const b = res ? ((await res.json().catch(() => null)) as (LetterState & { error?: string; entry?: LetterEntry }) | null) : null;
  return res?.ok && b ? { ok: true, data: b } : { ok: false, message: b?.error ?? "The server did not answer. Is python server.py running?" };
}

/** The static site after a reload: the in-browser copy is new, so a case closed earlier in this browser is closed
 * again from its stored line (same outcome, a new in-browser seal). */
export async function reclose(ref: string): Promise<CopyResult | null> {
  const e = isStaticSite ? localClosed()[ref] : undefined;
  if (!e) return null;
  const notes = Object.fromEntries(e.leftOpen.map((x) => [x.guessId, x.note]));
  const r = await relateCall("copyClose", [ref, { outcome: e.outcome, reason: e.reason, officer: e.officer, notes, letter: localLetters()[ref] ?? null }]);
  if (r.status !== 200) return null;
  const d = r.body as unknown as CaseCopy;
  return { ok: true, data: { ...d, closed: e, seal: d.seal ? { ...d.seal, outcome: e } : d.seal } };
}

/** `GET /api/closed`: every closed case, for the worklist ({ref: outcome, who, when}). */
/** rc1: the latest re-check of a sealed case after an amendment to a record it rested on (python -m tracelink.recheck). */
export interface RecheckChange { id: string; on: string; what: string; cause: boolean; supersedes?: string | null; replacement?: string | null; source?: string | null; label?: string | null }
export interface RecheckDiff { what: "gone" | "new" | "changed"; finding: string; check?: string | null; members?: string[] | null }
export interface Recheck {
  holds: boolean; line: string; at: string;
  /** sh1 part 6: the amendments the re-check applied, what it found different, and every re-check line on the case. */
  changes?: RecheckChange[]; differences?: RecheckDiff[]; history?: { holds: boolean; line: string; at: string }[];
}
export interface ClosedRow { outcome: string; outcomeLabel: string; reason: string; officer: string; at: string; letterSent: boolean; madeBy?: string | null; sealSha256?: string | null; recheck?: Recheck | null; review?: number }
export async function closedCases(): Promise<Record<string, ClosedRow>> {
  if (isStaticSite) return { ...((await shippedDemo())?.closed ?? {}), ...localClosed() };
  const res = await fetch("api/closed", { cache: "no-store" }).catch(() => null);
  const b = res?.ok ? ((await res.json().catch(() => null)) as { closed: Record<string, ClosedRow> } | null) : null;
  return b?.closed ?? {};
}

/** pd1 part 3: the part each open case copy is in, and each Prepare check's worklist line. */
export interface CasePartsAnswer {
  parts: Record<string, { part: "prepare" | "decide"; line: string | null; firstLook: boolean; review?: number }>;
  routes: Record<string, string | null>;
}

/** `GET /api/parts`. Null on the static site (its cases have no parts) or when the server has none. */
export async function caseParts(): Promise<CasePartsAnswer | null> {
  if (isStaticSite) return null;
  const res = await fetch("api/parts", { cache: "no-store" }).catch(() => null);
  const b = res?.ok ? ((await res.json().catch(() => null)) as CasePartsAnswer | null) : null;
  return b && b.parts ? b : null;
}

/** `GET /api/waiting` (sh1): for each open case copy, how many office records and amendments are new or changed since
 * it was made. Only cases with a copy are compared. The static site's office file never changes: nothing waits. */
export async function waitingCases(): Promise<Record<string, number>> {
  if (isStaticSite) return {};
  const res = await fetch("api/waiting", { cache: "no-store" }).catch(() => null);
  const b = res?.ok ? ((await res.json().catch(() => null)) as { waiting: Record<string, number> } | null) : null;
  return b?.waiting ?? {};
}

/** The agent's guesses on the case copy (tracelink/guesses.py, relate/guesses.ts): never records; what each would
 * change is worked out by the server (or Relate in the browser), not by the agent. */
export interface GuessFinding { check: string; title: string; members: string[]; names: string[]; why?: string; refs?: string[] }
export interface CaseGuess {
  guessId: string; kind: "link" | "same"; type: string | null; a: string; b: string; aName: string | null; bName: string | null;
  refs: string[]; reason: string; by: string; at: string; status: string; says: string;
  /** What in the copy argues against it (review/why-not/*.cypher), and the files those lines came from. */
  whyNot?: string[]; whyNotFrom?: string[];
  decisionReason?: string; decidedBy?: string; decidedAt?: string;
  /** pd1: why Decide sent this accepted link back to Prepare (it is a question again). */
  sentBackReason?: string; sentBackAt?: string;
  whatIf: { added: GuessFinding[]; gone: GuessFinding[]; caseFirm: { before: number | null; after: number | null }; ms: number };
  /** A suggestion from record linkage (4zu): the match weight, the cutoff it was listed at, and what each field added. */
  source?: "linkage"; matchWeight?: number; matchCutoff?: number; matchSettings?: string;
  matchReasons?: { reasons: MatchReason[]; start: number };
  /** 4zu part 5: who wrote the one-line reason of a record-linkage suggestion (the AI model, or the plain template). */
  reasonBy?: "model" | "template";
}
/** Record-linkage matches in the case copy at or above the officer's cutoff (tracelink/matches.cypher). */
export interface MatchReason { field: string; level: string; weight: number }
export interface MatchRow {
  a: string; b: string; kind: string; aName: string | null; bName: string | null; aWritten: string | null; bWritten: string | null;
  weight: number; probability: number; reasons: MatchReason[]; start: number; guessId: string | null;
  /** 4zu part 5: the two entries and the records the match rests on; what argues against it (review/why-not/); what
   * the nine checks would find if the two were one, worked out on listing for the first few rows (else absent). */
  refs: string[]; whyNot: string[]; whyNotFrom: string[]; whatIf?: CaseGuess["whatIf"] | null;
}
/** A pair an officer ruled out (a NOT_SAME link in the copy), with their reason and date. */
export interface RuledPair { a: string; b: string; kind: string; aName: string | null; bName: string | null; reason: string | null; at: string | null; case: string | null }
export interface CaseMatches { settings: string; method: string; cutoff: number; default: number; floor: number; rows: MatchRow[]; ruled?: RuledPair[] }
export interface GuessRun { mode: "agent" | "scripted"; model: string | null; summary: string; made: string[];
  refused: { kind: string; type: string | null; a: string; b: string; error: string }[]; seconds?: number; note?: string;
  /** 4zm: the model failed or gave nothing, so these are the scripted ones (note says which). */
  fallback?: boolean; usage?: AgentUsage; waitedSeconds?: number }
/** A record the officer opens before deciding: a node's values, or for a register row the link it stands for. */
export interface GuessRecord { kind: string; values: Record<string, string>;
  links?: { type: string; from: string; fromName: string | null; to: string; toName: string | null }[] }
/** One line of the review ledger (cases/ledger.jsonl; on the static site, this browser's local storage). */
export interface LedgerEntry {
  at: string; officer: string; case: string; guessId: string; kind: "link" | "same"; type: string | null;
  a: string; b: string; aName: string | null; bName: string | null; agentReason: string; by: string | null;
  records: { id: string; version: string | null }[]; decision: "accept" | "reject"; reason: string;
}
export interface CaseGuesses { ref: string; copy: "none" | "open" | "sealed"; guesses: CaseGuess[]; inBrowser?: boolean;
  records?: Record<string, GuessRecord>; ledger?: { file: string; decisions: number };
  /** The why-not files these guesses' lines came from: {file name: query}. */
  whyNotQueries?: Record<string, string>; matches?: CaseMatches | null;
  agent?: { live: boolean; model: string | null }; run?: GuessRun; decided?: LedgerEntry; ruling?: string | null;
  /** The guessId a weighed match was stored as (POST /match). */
  added?: string }
export type GuessResult = { ok: true; data: CaseGuesses } | { ok: false; message: string };

export async function caseGuesses(ref: string, propose = false, ticket?: string, signal?: AbortSignal, cutoff?: number | null): Promise<GuessResult> {
  if (!FIRM_REF.test(ref)) return { ok: false, message: "Guesses are for one firm (NV-T-nnn)." };
  if (isStaticSite) {
    const r = await relateCall(propose ? "propose" : "guesses", propose ? [ref, localRejections()] : [ref, cutoff ?? null, localRejections()]);
    return r.status === 200 ? { ok: true, data: withLocalLedger(r.body as unknown as CaseGuesses) } : { ok: false, message: String(r.body.error ?? r.status) };
  }
  let res: Response;
  try {
    const path = `api/case/${encodeURIComponent(ref)}/guesses`;
    res = propose
      ? await fetch(path, { method: "POST", cache: "no-store", signal, headers: { "Content-Type": "application/json" }, body: JSON.stringify(ticket ? { ticket } : {}) })
      : await fetch(cutoff != null ? `${path}?cutoff=${encodeURIComponent(String(cutoff))}` : path, { cache: "no-store" });
  } catch {
    return { ok: false, message: signal?.reason === TIMED_OUT ? TIMED_OUT_SAYS : "The server did not answer. Is python server.py running?" };
  }
  const b = (await res.json().catch(() => null)) as (CaseGuesses & { error?: string }) | null;
  if (res.ok && b) return { ok: true, data: b };
  return { ok: false, message: b?.error ?? `The server refused it (${res.status}).` };
}

/** `POST /api/case/<ref>/match`: one record-linkage match becomes a suggestion, with what the checks would find. */
export async function weighMatch(ref: string, a: string, b: string, cutoff: number | null): Promise<GuessResult> {
  if (isStaticSite) {
    const no = roleRefusal("match");
    if (no) return { ok: false, message: no };
    const r = await relateCall("match", [ref, { a, b, cutoff }, localRejections()]);
    return r.status === 200 ? { ok: true, data: withLocalLedger(r.body as unknown as CaseGuesses) } : { ok: false, message: String(r.body.error ?? r.status) };
  }
  const res = await fetch(`api/case/${encodeURIComponent(ref)}/match`, { method: "POST", cache: "no-store", headers: { "Content-Type": "application/json", ...asHeader() }, body: JSON.stringify({ a, b, cutoff }) }).catch(() => null);
  const d = res ? ((await res.json().catch(() => null)) as (CaseGuesses & { error?: string }) | null) : null;
  if (res?.ok && d) return { ok: true, data: d };
  return { ok: false, message: d?.error ?? "The server did not answer. Is python server.py running?" };
}

// ---------- the officer's decisions (tracelink/review.py; relate/review.ts in the browser) ----------

const LEDGER_KEY = "tracelink.reviewLedger";
/** On the static site the review ledger is kept in this browser's local storage (never sent anywhere). */
export function localLedger(): LedgerEntry[] {
  try { return JSON.parse(localStorage.getItem(LEDGER_KEY) ?? "[]") as LedgerEntry[]; } catch { return []; }
}
const localRejections = () => localLedger().filter((e) => e.decision === "reject");
const withLocalLedger = (d: CaseGuesses): CaseGuesses => ({ ...d, ledger: { file: "this browser's local storage", decisions: localLedger().length } });

export interface DecideBody { guessId: string; decision: "accept" | "reject"; reason: string; seen: string[]; officer?: string }
export type DecideResult = { ok: true; data: CaseGuesses } | { ok: false; message: string; changed?: { id: string; state: "changed" | "gone" }[] };

/** `POST /api/case/<ref>/decide`: accept or reject one guess with a one-line reason. */
export async function decideGuess(ref: string, body: DecideBody): Promise<DecideResult> {
  if (isStaticSite) {
    const no = roleRefusal("decide");
    if (no) return { ok: false, message: no };
    const r = await relateCall("decide", [ref, { ...body, officer: workingLabel() }]);
    if (r.status === 200) {
      const d = r.body as unknown as CaseGuesses;
      if (d.decided) localStorage.setItem(LEDGER_KEY, JSON.stringify([...localLedger(), d.decided]));
      return { ok: true, data: withLocalLedger(d) };
    }
    return { ok: false, message: String(r.body.error ?? r.status), changed: r.body.changed as never };
  }
  let res: Response;
  try {
    res = await fetch(`api/case/${encodeURIComponent(ref)}/decide`, { method: "POST", cache: "no-store", headers: { "Content-Type": "application/json", ...asHeader() }, body: JSON.stringify(body) });
  } catch {
    return { ok: false, message: "The server did not answer. Is python server.py running?" };
  }
  const b = (await res.json().catch(() => null)) as (CaseGuesses & { error?: string; changed?: { id: string; state: "changed" | "gone" }[] }) | null;
  if (res.ok && b) return { ok: true, data: b };
  return { ok: false, message: b?.error ?? `The server refused it (${res.status}).`, changed: b?.changed };
}

/** `POST /api/case/<ref>/refresh`: "Get changes" from the office store into the case copy (guesses kept). */
export async function refreshCopy(ref: string): Promise<{ ok: true } | { ok: false; message: string }> {
  if (isStaticSite) {
    const r = await relateCall("refresh", [ref]);
    return r.status === 200 ? { ok: true } : { ok: false, message: String(r.body.error ?? r.status) };
  }
  const res = await fetch(`api/case/${encodeURIComponent(ref)}/refresh`, { method: "POST", cache: "no-store", headers: { "Content-Type": "application/json" }, body: "{}" }).catch(() => null);
  const b = res ? ((await res.json().catch(() => null)) as { error?: string } | null) : null;
  return res?.ok ? { ok: true } : { ok: false, message: b?.error ?? "The server did not answer." };
}

/** `GET /api/case/<ref>/since`: records added or changed in the office store since the case copy was made (4zu).
 * The static site's office file never changes: `fixed` says so. */
export interface OfficeAmendment { id: string; kind?: string; on: string; source?: string; supersedes?: string; replacement?: string; what: string }
export interface OfficeSince {
  count: number; new: string[]; changed: string[]; sealed: boolean; from?: string; fixed?: boolean;
  /** sh1 part 4: amendments in the office that supersede a record in the copy, not pulled in yet. */
  amendments?: OfficeAmendment[]; amendmentsError?: string;
}
export async function officeSince(ref: string): Promise<OfficeSince | null> {
  if (isStaticSite) return { count: 0, new: [], changed: [], sealed: false, fixed: true };
  const res = await fetch(`api/case/${encodeURIComponent(ref)}/since`, { cache: "no-store" }).catch(() => null);
  return res?.ok ? ((await res.json().catch(() => null)) as OfficeSince | null) : null;
}

/** `POST /api/case/<ref>/pull`: "Pull them in": the office's new and changed records come into the case copy. */
export interface PullResult { pulled: string[]; updated: string[]; left: number; copy: CaseCopy; amended?: string[]; amendments?: OfficeAmendment[]; same?: boolean; line?: string | null }
export async function pullSince(ref: string): Promise<{ ok: true; data: PullResult } | { ok: false; message: string }> {
  const res = await fetch(`api/case/${encodeURIComponent(ref)}/pull`, { method: "POST", cache: "no-store", headers: { "Content-Type": "application/json" }, body: "{}" }).catch(() => null);
  const b = res ? ((await res.json().catch(() => null)) as (PullResult & { error?: string }) | null) : null;
  return res?.ok && b ? { ok: true, data: b } : { ok: false, message: b?.error ?? "The server did not answer." };
}

/** Brief me found records new in the office since the copy: the case copy card looks again. */
export const OFFICE_CHANGED = "tracelink:office-changed";

// ---------- several explanations, each tested on its own throwaway copy (tracelink/explain.py; relate/explain.ts) ----------

export interface ExplLine { text: string; refs: string[]; evidence: string }
export interface Explanation {
  key: string; title: string; lawful: boolean; why?: string;
  supports: ExplLine[]; contradicts: ExplLine[]; missing: string[]; dropped: { text: string; why: string }[];
  facts: number | null;
  guess: { guessId: string; kind: "link" | "same"; type: string | null; a: string; b: string } | null; inCopy: string[];
  checks: { added: { check: string; title: string; members: string[] }[]; gone: { check: string; title: string; members: string[] }[]; found: number };
  ms: number;
}
export interface CaseExplanations {
  ref: string; state: "none" | "done"; inBrowser?: boolean; by?: string; note?: string; usage?: AgentUsage; seconds?: number;
  subject?: { o: string; kind: "firm" | "foreign"; why: string; x: string; xName: string; oName: string } | null;
  explanations?: Explanation[]; copies?: number; ms?: number; parallel?: number;
  agent?: { live: boolean; model: string | null };
}
export type ExplainResult = { ok: true; data: CaseExplanations } | { ok: false; message: string };

/** `GET|POST /api/case/<ref>/explanations`: the last test of the explanations, or (run) a new one. */
export async function caseExplanations(ref: string, run = false, ticket?: string, signal?: AbortSignal): Promise<ExplainResult> {
  if (!FIRM_REF.test(ref)) return { ok: false, message: "Explanations are for one firm (NV-T-nnn)." };
  if (isStaticSite) {
    const r = await relateCall(run ? "explain" : "explanations", [ref]);
    return r.status === 200 ? { ok: true, data: r.body as unknown as CaseExplanations } : { ok: false, message: String(r.body.error ?? r.status) };
  }
  let res: Response;
  try {
    const path = `api/case/${encodeURIComponent(ref)}/explanations`;
    res = run
      ? await fetch(path, { method: "POST", cache: "no-store", signal, headers: { "Content-Type": "application/json" }, body: JSON.stringify(ticket ? { ticket } : {}) })
      : await fetch(path, { cache: "no-store" });
  } catch {
    return { ok: false, message: signal?.reason === TIMED_OUT ? TIMED_OUT_SAYS : "The server did not answer. Is python server.py running?" };
  }
  const b = (await res.json().catch(() => null)) as (CaseExplanations & { error?: string }) | null;
  if (res.ok && b) return { ok: true, data: b };
  return { ok: false, message: b?.error ?? `The server refused it (${res.status}).` };
}

/* ---------- Routes (4zy): how a record is linked to the case firm, asked of Relate on the case copy ---------- */
export interface RouteSource { label: string; who: string; ids: string[]; prefix: string }
export interface RoutePayment { id: string; date: string | null; amount: number; from: string | null; to: string | null; fromName: string; toName: string; note: string | null }
export interface RouteStep {
  n: number; kind: string; possible: boolean; text: string; stops: string[]; nodes: string[]; records: string[];
  sources: RouteSource[]; links: { type: string; from: string; to: string }[];
  payments?: RoutePayment[]; totals?: { from: string; fromName: string; to: string; toName: string; amount: number }[];
}
export interface RouteFinding { check: string; name: string; why: string; ask: string | null; lawful: string[] }
export interface Route {
  name: string; steps: RouteStep[]; stops: string[]; links: number; possible: boolean; outside: boolean;
  nodes: string[]; records: string[]; closing: { findings: RouteFinding[]; lines: string[] };
}
export interface CaseRoutes {
  from: string; to: string; case: string; state: "found" | "none" | "hubs" | "hub" | "timeout";
  routes: Route[]; hubs: { id: string; name: string; why: string; routes: number }[];
  /** Routes of the shortest length past the 3 shown, named in a note; each can be swapped in (4zz). */
  ties?: Route[];
  /** The checks that fired on the case: "each payment on or after the one before" shows only on R6/R7 cases. */
  checks?: string[];
  hub?: { id: string; name: string; why: string }; names?: Record<string, string>; kinds?: Record<string, string>;
  cypher?: string; maxLinks?: number; ms?: number; store?: string; error?: string;
}
export type RoutesResult = { ok: true; data: CaseRoutes } | { ok: false; message: string; timeout?: boolean };
const ROUTE_WAIT_MS = 5000;

/** `GET /api/case/<ref>/routes?from=&to=`; on the static site the browser's worker answers from its case copy. */
export async function caseRoutes(ref: string, from: string, to?: string): Promise<RoutesResult> {
  if (!FIRM_REF.test(ref)) return { ok: false, message: "Routes are asked on one firm's case (NV-T-nnn)." };
  if (isStaticSite) {
    const r = await relateCall("routes", [ref, from, to ?? ""]);
    return r.status === 200 ? { ok: true, data: r.body as unknown as CaseRoutes } : { ok: false, message: String(r.body.error ?? r.status) };
  }
  const q = new URLSearchParams({ from, ...(to ? { to } : {}) });
  const ctl = new AbortController();
  const t = setTimeout(() => ctl.abort(), ROUTE_WAIT_MS + 1500);
  try {
    const res = await fetch(`api/case/${encodeURIComponent(ref)}/routes?${q}`, { cache: "no-store", signal: ctl.signal });
    const b = (await res.json().catch(() => null)) as CaseRoutes | null;
    if (res.status === 504 || b?.state === "timeout") return { ok: false, timeout: true, message: "timeout" };
    if (res.ok && b) return { ok: true, data: b };
    return { ok: false, message: b?.error ?? `The server refused it (${res.status}).` };
  } catch {
    return ctl.signal.aborted ? { ok: false, timeout: true, message: "timeout" } : { ok: false, message: "The server did not answer. Is python server.py running?" };
  } finally { clearTimeout(t); }
}

// ---------- "Check this case again" on a closed case (sh1 part 5): python -m tracelink.verify_case on the server ----------

export interface VerifyResult {
  ok: boolean; case: string; seal?: string; lines: string[]; problems: string[]; error?: string; command: string; altered?: boolean;
  /** Checked in this browser (static site): the plain export and the nine checks, not the Relate file. */
  inBrowser?: boolean;
  found?: { check: string; title: string; members: string[] }[]; names?: Record<string, string>;
}
/** `POST /api/case/<ref>/verify` ({altered: true}: the shipped altered demo copy). On the static site a case the build
 * sealed is checked in the browser (verifyShipped); "See a check fail" is server only. */
export const verifyCase = async (ref: string, altered = false, review?: number): Promise<Written<VerifyResult>> => {
  if (isStaticSite && !altered) return verifyShipped(ref);
  return send<VerifyResult>("POST", `case/${encodeURIComponent(ref)}/verify`, altered ? { altered: true } : review ? { review } : {});
};

// ---------- a second review (ro2): a sealed case that came back is opened again on a new copy ----------

/** `POST /api/case/<ref>/reopen`: the officer opens a second review. The server only (the static site cannot). */
export async function reopenCase(ref: string): Promise<CopyResult> {
  if (isStaticSite) return { ok: false, message: "Opening a second review needs the server (python server.py)." };
  const res = await fetch(`api/case/${encodeURIComponent(ref)}/reopen`, { method: "POST", cache: "no-store", headers: { "Content-Type": "application/json", ...asHeader() }, body: "{}" }).catch(() => null);
  const b = res ? ((await res.json().catch(() => null)) as (CaseCopy & { error?: string }) | null) : null;
  if (res?.ok && b) return { ok: true, data: b };
  return { ok: false, message: b?.error ?? "The server did not answer. Is python server.py running?" };
}

/** One earlier review, sealed and read only: its seal (outcome, findings, decisions), close line and re-checks. */
export interface EarlierReview {
  review: number; file: string;
  seal: { sealSha256?: string; sealedAt: string; outcome?: Closed; result?: { check: string; title: string; members: string[] }[]; decisions?: SealDecision[]; letter?: { line?: string } } | null;
  closed: Closed | null;
  rechecks: { holds: boolean; line: string; at: string; changes?: RecheckChange[] }[];
}
/** `GET /api/case/<ref>/reviews`: the case's earlier reviews (empty on the static site). */
export async function caseReviews(ref: string): Promise<EarlierReview[]> {
  if (isStaticSite) return [];
  const res = await fetch(`api/case/${encodeURIComponent(ref)}/reviews`, { cache: "no-store" }).catch(() => null);
  const b = res?.ok ? ((await res.json().catch(() => null)) as { earlier: EarlierReview[] } | null) : null;
  return b?.earlier ?? [];
}

/** "Check this case again" on the static site (showcase-ux.md §4.3, no-install row): the shipped plain export's
 * fingerprint against the seal's, then the nine checks on it in this browser's Relate against the officer's result.
 * The Relate file itself is not shipped; the installed app checks it (python -m tracelink.verify_case). */
export async function verifyShipped(ref: string): Promise<Written<VerifyResult>> {
  const demo = await shippedDemo();
  const s = demo?.sealed[ref];
  const command = `python -m tracelink.verify_case cases/${ref}.seal.json`;
  if (!s) return { ok: false, status: 404, message: "this case was not sealed when the site was built" };
  const base: VerifyResult = { ok: false, case: ref, lines: [], problems: [], command, found: s.found, names: s.names, inBrowser: true };
  let text: string;
  try {
    const res = await fetch(`data/${s.export}`, { cache: "no-cache" });
    if (!res.ok) return { ok: true, data: { ...base, error: `the plain export did not load (${res.status})` } };
    text = await res.text();
  } catch { return { ok: true, data: { ...base, error: "the plain export did not load" } }; }
  const sha = await sha256Hex(text);
  const problems: string[] = [];
  if (sha !== s.exportSha256) problems.push(`plain export: fingerprint ${sha.slice(0, 12)}…, the seal says ${s.exportSha256.slice(0, 12)}…`);
  if (!s.sameChecks) return { ok: true, data: { ...base, problems, error: "the checks in this site are not the version the officer ran" } };
  const r = await relateCall("verifyExport", [ref, text]);
  if (r.status !== 200 || r.body.error) return { ok: true, data: { ...base, problems, error: String(r.body.error ?? r.status) } };
  const now = (r.body.hits ?? []) as { check: string; members: string[]; value: number }[];
  const key = (h: { check: string; members: string[]; value: number }) => `${h.check} (${[...h.members].sort().join(", ")}) ${Number(h.value).toFixed(2)}`;
  const was = new Set(s.found.map(key)), is = new Set(now.map(key));
  for (const k of was) if (!is.has(k)) problems.push(`in the officer's result, not found now: ${k}`);
  for (const k of is) if (!was.has(k)) problems.push(`found now, not in the officer's result: ${k}`);
  return { ok: true, data: { ...base, ok: problems.length === 0, problems } };
}

async function sha256Hex(text: string): Promise<string> {
  const d = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return [...new Uint8Array(d)].map((b) => b.toString(16).padStart(2, "0")).join("");
}
