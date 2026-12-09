import { GroupIds } from "../groupIds";
import { useEffect, useMemo, useRef, useState } from "react";
import { REL_ORDER, REL_READS, isRel, type RelId } from "../checks";
import { Arrows, CheckChips, Term } from "../components";
import { caseParts, closedCases, loadRows, waitingCases, type CasePartsAnswer, type ClosedRow, type Meta, type Row } from "../data";
import { isStaticSite } from "../relate/client";

const SIZE = 25;

/** A case's routing status, in words. */
export const REL_STATUS: Record<string, string> = {
  slot: "Asked this month",
  queued: "Waiting for a slot",
};

export function relNamesOf(meta: Meta): Partial<Record<RelId, string>> {
  return Object.fromEntries(Object.entries(meta.relChecks ?? {}).map(([id, r]) => [id, r!.name]));
}

export function reasonOf(r: Pick<Row, "top" | "topDetail">, relNames: Partial<Record<RelId, string>> = {}): string {
  // The server's detail already starts with the check's name ("Pass-through: …").
  if (r.top && isRel(r.top)) return r.topDetail ?? relNames[r.top] ?? "Relationship check";
  return "No check fired on this firm.";
}

/** sh1: the Status filter's options beyond the routing ones, read from the case copies and the ledger. */
export const CASE_STATUS: Record<string, string> = {
  closed: "Closed",
  back: "Back with you: no longer holds",
  second: "Second review",
  changes: "New records since the copy",
};

/** The firm whose case copy closes for this row: the firm itself, or a group case's addressee. */
const closingFirm = (r: Row) => (r.kind === "group" ? r.addressee ?? r.members?.[0] ?? r.ref : r.ref);

/** pd1 part 3: an open case's part. A case with a copy is in the part its copy says (it moves on hand-over and send
 * back); a case not opened yet is in the part its checks' routes give. Null on the static site and for closed cases.
 * `line`: under "Preparing", why (the check's blind-run line, or "Sent back from Decide"). */
export function partOf(r: Row, parts: CasePartsAnswer | null, closed: Record<string, ClosedRow>):
  { part: "prepare" | "decide"; line: string | null; deciding: boolean } | null {
  if (!parts || closed[closingFirm(r)]) return null;
  const live = parts.parts[closingFirm(r)];
  if (live) return { part: live.part, line: live.line, deciding: live.part === "decide" && live.firstLook };
  if (!r.relPart) return null;
  const c = r.relPrepare?.[0];
  return { part: r.relPart, line: r.relPart === "prepare" && c ? parts.routes[c] ?? `${c} is new and not tested yet` : null, deciding: false };
}

export const PART_STATUS = { prepare: "Preparing", decide: "Ready to decide" } as const;

/** The status in words; a closed case says how it ended (4zv); an open case says its part (pd1). */
function statusOf(r: Row, closed: Record<string, ClosedRow>, parts: CasePartsAnswer | null = null): string {
  const c = closed[closingFirm(r)];
  if (c) return `Closed · ${c.outcomeLabel}`;
  const p = partOf(r, parts, closed);
  // ro1: whose turn it is, the analyst's in Prepare, the officer's in Decide. ro2: a case opened again says so first.
  const second = (parts?.parts[closingFirm(r)]?.review ?? 1) > 1 ? "Second review · " : "";
  if (p) return `${second}${p.deciding ? "Deciding: risk to address" : PART_STATUS[p.part]} · with the ${p.part === "prepare" ? "analyst" : "officer"}`;
  return r.relStatus ? REL_STATUS[r.relStatus] ?? r.relStatus : "";
}

/** Under an open case's part: why it is in Prepare, or in Decide its slot this month ("Asked this month"). */
function PartLine({ r, parts, closed }: { r: Row; parts: CasePartsAnswer | null; closed: Record<string, ClosedRow> }) {
  const p = partOf(r, parts, closed);
  if (!p) return null;
  const line = p.part === "prepare" ? p.line : r.relStatus ? REL_STATUS[r.relStatus] ?? null : null;
  return line ? <span className="part-line small muted">{line}</span> : null;
}

/** Under the status: rc1's re-check of a sealed case (green "Still holds", amber "No longer holds"), and for an open
 * case copy, an outline badge when the office has new or changed records since it was made (sh1). */
function StatusBadges({ c, waiting }: { c?: ClosedRow; waiting?: number }) {
  const r = c?.recheck;
  if (!r && !waiting) return null;
  return (
    <span className="status-badges">
      {r && <span className={`badge ${r.holds ? "green" : "amber"}`}>{r.holds ? "Still holds" : "No longer holds"}</span>}
      {!c && waiting ? <span className="badge outline">New records since the copy</span> : null}
    </span>
  );
}

/** The "came back" card's text, from the case's own closing and re-check (never a fixed story). */
function cameBackText(c?: ClosedRow): string {
  const cause = c?.recheck?.changes?.find((x) => x.cause) ?? c?.recheck?.changes?.[0];
  const how = c?.outcome === "request-sent" ? "Closed after an information request." : "Closed and sealed.";
  const what = cause?.source === "tax-returns" ? "the firm amended its tax return" : "a record it rested on was amended";
  return `${how} Then ${what}, so the checks ran again on the sealed file: the finding no longer holds.`;
}

/** Whether a row matches the Status filter. */
function statusMatches(status: string, r: Row, closed: Record<string, ClosedRow>, waiting: Record<string, number>,
  parts: CasePartsAnswer | null = null): boolean {
  if (status === "") return true;
  if (status === "prepare" || status === "decide") return partOf(r, parts, closed)?.part === status;
  const c = closed[closingFirm(r)];
  if (status === "closed") return !!c;
  if (status === "back") return c?.recheck?.holds === false;
  if (status === "second") return !c && (parts?.parts[closingFirm(r)]?.review ?? 1) > 1;
  if (status === "changes") return !c && (waiting[closingFirm(r)] ?? 0) > 0;
  return !c && r.relStatus === status;
}

export function Worklist({ meta, query }: { meta: Meta; query: URLSearchParams }) {
  const [rows, setRows] = useState<Row[] | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const check = query.get("check") ?? "";
  const status = query.get("status") ?? "";
  const page = Math.max(1, Number(query.get("page") ?? "1") || 1);
  const listHead = useRef<HTMLHeadingElement>(null);
  const relNames = relNamesOf(meta);
  const relIds = REL_ORDER.filter((id) => meta.relChecks?.[id]);

  const [closed, setClosed] = useState<Record<string, ClosedRow>>({});
  const [waiting, setWaiting] = useState<Record<string, number>>({});
  const [parts, setParts] = useState<CasePartsAnswer | null>(null);
  useEffect(() => {
    caseParts().then(setParts, () => setParts(null));
    loadRows().then(setRows, (e) => setErr(String(e)));
    closedCases().then(setClosed, () => setClosed({}));
    waitingCases().then(setWaiting, () => setWaiting({}));
  }, []);

  const set = (k: string, v: string) => {
    const q = new URLSearchParams(query);
    if (v) q.set(k, v);
    else q.delete(k);
    if (k !== "page") q.delete("page");
    const s = q.toString();
    window.location.hash = `#/${s ? `?${s}` : ""}`;
    if (k === "page") requestAnimationFrame(() => listHead.current?.focus());
  };

  const filtered = useMemo(() => {
    if (!rows) return [];
    return rows.filter(
      (r) => (check === "" || (isRel(check) && (r.rel ?? []).includes(check))) && statusMatches(status, r, closed, waiting, parts),
    );
  }, [rows, check, status, closed, waiting, parts]);
  // pd1 §11.5: the count line names both parts; only Decide work takes an officer's time.
  const nPart = (k: "prepare" | "decide") => filtered.filter((r) => partOf(r, parts, closed)?.part === k).length;
  // sh1 §4.1: the cases a decided case came back on, or a copy has something waiting; first in the list's order.
  const cameBack = rows?.find((r) => closed[closingFirm(r)]?.recheck?.holds === false);
  const hasNew = rows?.find((r) => !closed[closingFirm(r)] && (waiting[closingFirm(r)] ?? 0) > 0);

  const pages = Math.max(1, Math.ceil(filtered.length / SIZE));
  const p = Math.min(page, pages);
  const shown = filtered.slice((p - 1) * SIZE, p * SIZE);
  const first = rows?.[0]?.ref;

  return (
    <div className="stack">
      <div className="page-head">
        <h1>Worklist</h1>
        <p className="lede">Which firms to ask this month, and the records to ask with.</p>
        <Headline meta={meta} shut={closedBy(rows, closed)} />
        <p className="wl-intro">
          Nine relationship checks find links between firms that their returns do not declare, ordered by the amount behind each one.
          An agent drafts each case brief from the graph; every claim cites its records. A flag is a question, not a finding.
        </p>
      </div>

      <section aria-labelledby="demo-h" className="stack-sm">
        <h2 id="demo-h">Start here</h2>
        <div className="demo-strip">
          <DemoCard refId={first} title="The first case on the list" text="The largest amount behind a pattern. Open it to see each claim and the records behind it." />
          <DemoCard refId={meta.demo.ordinary} title="An ordinary firm" text="No check fired and no firm shares a director, address or account with it. Nothing to ask." />
          {meta.linkageDemo && (
            <DemoCard refId={meta.demo.linkage} title="Two entries, maybe one person"
              text={`No check fires yet. Record matching (no AI) found \u201c${meta.linkageDemo.aName}\u201d and \u201c${meta.linkageDemo.bWritten}\u201d in the register, which may be one person. See what the checks would find if so.`} />
          )}
        </div>
        {(cameBack || hasNew) && (<>
          <h3 id="after-h" className="strip-head">After a case is decided</h3>
          <div className="demo-strip" role="group" aria-labelledby="after-h">
            <DemoCard refId={cameBack?.ref} ids={cameBack?.members} title="A closed case that came back"
              text={cameBack ? cameBackText(closed[closingFirm(cameBack)]) : ""} />
            <DemoCard refId={hasNew?.ref} ids={hasNew?.members} title="New records since the copy"
              text="The office received a correction after this case was copied. Pull it into the case file and see whether the finding changes." />
          </div>
        </>)}
      </section>

      <section aria-labelledby="list-h" className="stack-sm">
        <h2 id="list-h" ref={listHead} tabIndex={-1}>
          Cases
          {pages > 1 ? <span className="sr-only">, page {p} of {pages}</span> : null}
        </h2>
        <div className="filters">
          <label className="field">
            Check
            <select value={check} onChange={(e) => set("check", e.target.value)}>
              <option value="">All checks</option>
              {relIds.map((id) => (
                <option key={id} value={id}>{id} {relNames[id]}</option>
              ))}
            </select>
          </label>
          <label className="field">
            Status
            <select value={status} onChange={(e) => set("status", e.target.value)}>
              <option value="">Any status</option>
              {parts && <option value="decide">{PART_STATUS.decide}</option>}
              {parts && <option value="prepare">{PART_STATUS.prepare}</option>}
              <option value="slot">{REL_STATUS.slot}</option>
              <option value="queued">{REL_STATUS.queued}</option>
              {Object.entries(CASE_STATUS).filter(([k]) => !(isStaticSite && k === "changes")).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </label>
          {(check || status) && (
            <button className="btn ghost" type="button" onClick={() => (window.location.hash = "#/")}>Clear filters</button>
          )}
        </div>
        {isRel(check) && meta.relChecks?.[check] && (
          <p className="small check-line">
            <span className="mono">{check}</span> <strong>{relNames[check]}</strong>
            {meta.relChecks[check]!.asks ? <>: {meta.relChecks[check]!.asks}</> : null} Reads: {REL_READS[check]}
          </p>
        )}
        <p className="count-line" role="status">
          {err ? "The worklist could not be loaded." : !rows ? "Loading cases…" : `${filtered.length.toLocaleString("en-GB")} ${filtered.length === 1 ? "case" : "cases"}${parts && !status ? ` · ${nPart("decide")} ready to decide · ${nPart("prepare")} preparing` : ""}${filtered.length > SIZE ? `, showing ${(p - 1) * SIZE + 1}–${Math.min(p * SIZE, filtered.length)}` : ""}`}
        </p>

        {err && (
          <div className="stack-sm">
            <p>The worklist could not be loaded.</p>
            <p><button className="btn" type="button" onClick={() => { setErr(null); loadRows().then(setRows, (e) => setErr(String(e))); }}>Try again</button></p>
          </div>
        )}
        {rows && filtered.length === 0 && (
          <div className="card stack-sm">
            <p>No case matches these filters.</p>
            <p><button className="btn" type="button" onClick={() => (window.location.hash = "#/")}>Clear filters</button></p>
          </div>
        )}

        {shown.length > 0 && (<>
        <div className="table-wrap table-desktop" tabIndex={0} role="region" aria-label="Cases, table">
          <table>
            <thead>
              <tr>
                <th scope="col" className="num">Order</th>
                <th scope="col">Case</th>
                <th scope="col">Checks</th>
                <th scope="col">Why</th>
                <th scope="col">Status</th>
              </tr>
            </thead>
            <tbody>
              {shown.map((r) => (
                <tr key={r.ref} className="link-row">
                  <td className="num muted">{r.relPos ?? "–"}</td>
                  <td><RefCell r={r} /></td>
                  <td><CheckChips rel={r.rel} relNames={relNames} /></td>
                  <td className="reason"><Arrows text={reasonOf(r, relNames)} /></td>
                  <td className={closed[closingFirm(r)] ? "closed-status" : undefined}>{statusOf(r, closed, parts) || "–"}<PartLine r={r} parts={parts} closed={closed} /><StatusBadges c={closed[closingFirm(r)]} waiting={waiting[closingFirm(r)]} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <ul className="cards-mobile" style={{ listStyle: "none", padding: 0, margin: 0 }}>
          {shown.map((r) => (
            <li key={r.ref} className="wl-card">
              <div className="wl-card-head">
                <RefCell r={r} />
                <span className={`small ${closed[closingFirm(r)] ? "closed-status" : "muted"}`}>{statusOf(r, closed, parts)}<PartLine r={r} parts={parts} closed={closed} /><StatusBadges c={closed[closingFirm(r)]} waiting={waiting[closingFirm(r)]} /></span>
              </div>
              <div className="reason small"><Arrows text={reasonOf(r, relNames)} /></div>
              <CheckChips rel={r.rel} relNames={relNames} />
            </li>
          ))}
        </ul>
        </>)}

        {pages > 1 && (
          <nav className="pager" aria-label="Worklist pages">
            <span className="count-line">Page {p} of {pages}</span>
            <span className="row" style={{ gap: 6 }}>
              {p > 1 && <button className="btn" type="button" onClick={() => set("page", String(p - 1))}>Previous</button>}
              {p < pages && <button className="btn" type="button" onClick={() => set("page", String(p + 1))}>Next</button>}
            </span>
          </nav>
        )}
        <p className="note-line">
          Order is by the largest amount behind the pattern. No money is counted as tax due: a <Term t="Relationship check">relationship check</Term> raises
          a question to the firms, and an officer decides what to do with the answer.
        </p>
      </section>
    </div>
  );
}

/** The case link; a group case names its members under it. */
function RefCell({ r }: { r: Row }) {
  if (r.kind !== "group") return <a className="wl-ref" href={`#/case/${r.ref}`}>{r.ref}</a>;
  const m = [...(r.members ?? [])].sort(); // same order as the case page title and breadcrumb
  return (
    <span className="stack-sm" style={{ gap: 2 }}>
      <a className="wl-ref" href={`#/case/${r.ref}`}>
        {m.length === 1 ? "Group case: 1 firm" : `Group case: ${m.length} firms`}
      </a>
      <span className="small muted mono"><GroupIds ids={m} /></span>
    </span>
  );
}

function DemoCard({ refId, title, text, ids }: { refId?: string; title: string; text: string; ids?: string[] }) {
  if (!refId) return null;
  return (
    <a className="demo-card" href={`#/case/${refId}`}>
      <h3>{title}</h3>
      <span className="small muted">{text}</span>
      <span className="go">Open {[...(ids ?? refId.split("+"))].sort().join(" + ")}</span>
    </a>
  );
}

/** sh1: how many closed cases each routing status holds, so the headline counts only the open ones. */
function closedBy(rows: Row[] | null, closed: Record<string, ClosedRow>): Record<string, number> {
  const out: Record<string, number> = {};
  for (const r of rows ?? []) if (closed[closingFirm(r)] && r.relStatus) out[r.relStatus] = (out[r.relStatus] ?? 0) + 1;
  return out;
}

/** The one number an officer needs first: how many cases, on how many firms, how many to ask this month and how many
 * are closed (a closed case is neither to ask nor waiting). */
function Headline({ meta, shut }: { meta: Meta; shut: Record<string, number> }) {
  const g = meta.groups;
  if (!g) return null;
  const n = (x: number) => x.toLocaleString("en-GB");
  const slot = Math.max(0, (g.status.slot ?? 0) - (shut.slot ?? 0));
  const queued = Math.max(0, (g.status.queued ?? 0) - (shut.queued ?? 0));
  const nShut = Object.values(shut).reduce((a, b) => a + b, 0);
  return (
    <p className="wl-headline">
      <span className="keep"><strong>{n(g.cases)} {g.cases === 1 ? "case" : "cases"}</strong> on {n(g.firms)} of {n(meta.filers)} firms</span>
      <span aria-hidden="true"> · </span>
      <span className="keep"><strong>{n(slot)} to ask this month</strong>{queued > 0 && `, ${n(queued)} waiting`}{nShut > 0 && `, ${n(nShut)} closed`}</span>
      <span aria-hidden="true"> · </span>
      <span className="keep">each backed by its records</span>
    </p>
  );
}
