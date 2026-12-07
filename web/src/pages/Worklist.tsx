import { GroupIds } from "../groupIds";
import { useEffect, useMemo, useRef, useState } from "react";
import { REL_ORDER, REL_READS, isRel, type RelId } from "../checks";
import { Arrows, CheckChips, Term } from "../components";
import { closedCases, loadRows, type ClosedRow, type Meta, type Row } from "../data";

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

/** The firm whose case copy closes for this row: the firm itself, or a group case's addressee. */
const closingFirm = (r: Row) => (r.kind === "group" ? r.addressee ?? r.members?.[0] ?? r.ref : r.ref);

/** The status in words; a closed case says how it ended (4zv). */
function statusOf(r: Row, closed: Record<string, ClosedRow>): string {
  const c = closed[closingFirm(r)];
  if (c) return `Closed: ${c.outcomeLabel}`;
  return r.relStatus ? REL_STATUS[r.relStatus] ?? r.relStatus : "";
}

/** rc1: a sealed case re-checked after an amendment to a record it rested on says whether it still holds. */
function RecheckPill({ c }: { c?: ClosedRow }) {
  const r = c?.recheck;
  if (!r) return null;
  return <> <span className={`badge ${r.holds ? "green" : "amber"}`}>{r.holds ? "Still holds" : "No longer holds"}</span></>;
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
  useEffect(() => {
    loadRows().then(setRows, (e) => setErr(String(e)));
    closedCases().then(setClosed, () => setClosed({}));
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
      (r) => (check === "" || (isRel(check) && (r.rel ?? []).includes(check))) && (status === "" || r.relStatus === status),
    );
  }, [rows, check, status]);

  const pages = Math.max(1, Math.ceil(filtered.length / SIZE));
  const p = Math.min(page, pages);
  const shown = filtered.slice((p - 1) * SIZE, p * SIZE);
  const first = rows?.[0]?.ref;

  return (
    <div className="stack">
      <div className="page-head">
        <h1>Worklist</h1>
        <p className="lede">Which firms to ask this month, and the records to ask with.</p>
        <Headline meta={meta} />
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
              <option value="slot">{REL_STATUS.slot}</option>
              <option value="queued">{REL_STATUS.queued}</option>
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
          {err ? "The worklist could not be loaded." : !rows ? "Loading cases…" : `${filtered.length.toLocaleString("en-GB")} ${filtered.length === 1 ? "case" : "cases"}${filtered.length > SIZE ? `, showing ${(p - 1) * SIZE + 1}–${Math.min(p * SIZE, filtered.length)}` : ""}`}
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
                  <td className={closed[closingFirm(r)] ? "closed-status" : undefined}>{statusOf(r, closed) || "–"}<RecheckPill c={closed[closingFirm(r)]} /></td>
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
                <span className={`small ${closed[closingFirm(r)] ? "closed-status" : "muted"}`}>{statusOf(r, closed)}<RecheckPill c={closed[closingFirm(r)]} /></span>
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
  const m = r.members ?? [];
  return (
    <span className="stack-sm" style={{ gap: 2 }}>
      <a className="wl-ref" href={`#/case/${r.ref}`}>
        {m.length === 1 ? "Group case: 1 firm" : `Group case: ${m.length} firms`}
      </a>
      <span className="small muted mono"><GroupIds ids={m} /></span>
    </span>
  );
}

function DemoCard({ refId, title, text }: { refId?: string; title: string; text: string }) {
  if (!refId) return null;
  return (
    <a className="demo-card" href={`#/case/${refId}`}>
      <h3>{title}</h3>
      <span className="small muted">{text}</span>
      <span className="go">Open {refId.split("+").join(" + ")}</span>
    </a>
  );
}

/** The one number an officer needs first: how many cases, on how many firms, and how many to ask this month. */
function Headline({ meta }: { meta: Meta }) {
  const g = meta.groups;
  if (!g) return null;
  const n = (x: number) => x.toLocaleString("en-GB");
  const slot = g.status.slot ?? 0;
  const queued = g.status.queued ?? 0;
  return (
    <p className="wl-headline">
      <span className="keep"><strong>{n(g.cases)} {g.cases === 1 ? "case" : "cases"}</strong> on {n(g.firms)} of {n(meta.filers)} firms</span>
      <span aria-hidden="true"> · </span>
      <span className="keep"><strong>{n(slot)} to ask this month</strong>{queued > 0 && `, ${n(queued)} waiting`}</span>
      <span aria-hidden="true"> · </span>
      <span className="keep">each backed by its records</span>
    </p>
  );
}
