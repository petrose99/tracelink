import { useEffect, useRef, useState } from "react";
import { isStaticSite } from "../relate/client";
import { FIRM_REF, loadBrief, loadGraphHealth, type AgentInfo, type Brief, type BriefRecord } from "../data";

const TOOL_WORDS: Record<string, string> = {
  schema: "what is in the graph", taxpayer: "the firm's register entry", money: "its bank payments",
  run_checks: "the nine checks", record: "a record", cypher: "its own Cypher query",
};
const REFS_SHOWN = 6;

/** "Brief me": the case agent reads this firm's records in Relate (read-only tools) and drafts a brief. Every claim
 * names its records, each one opens on the record itself, and a claim citing a record not in the graph is dropped
 * before it is shown. The agent prepares; the officer decides. */
/** Asked when the officer presses Ask with the box empty, so the button always does something (4p). */
const EXAMPLE_Q = "who else does its director run?";

export function BriefPanel({ firm, forGroup }: { firm: string; forGroup: boolean }) {
  const [agent, setAgent] = useState<AgentInfo | null | "off">(null);
  const [busy, setBusy] = useState(false);
  const [secs, setSecs] = useState(0);
  const [b, setB] = useState<Brief | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [q, setQ] = useState("");
  const stop = useRef<AbortController | null>(null);
  const out = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (isStaticSite) { setAgent({ live: false, model: null, fallbacks: [], tools: [] }); return; }
    loadGraphHealth().then((a) => setAgent(a.state === "ok" && a.data.agent ? a.data.agent : "off"), () => setAgent("off"));
  }, []);
  useEffect(() => {
    setB(null); setErr(null); setQ("");
    return () => stop.current?.abort();
  }, [firm]);
  useEffect(() => {
    if (!busy) return;
    setSecs(0);
    const t = window.setInterval(() => setSecs((s) => s + 1), 1000);
    return () => window.clearInterval(t);
  }, [busy]);

  const run = async (question?: string) => {
    stop.current?.abort();
    const ac = new AbortController();
    stop.current = ac;
    setBusy(true); setErr(null);
    const r = await loadBrief(firm, question, ac.signal);
    if (ac.signal.aborted && !r.ok) { setBusy(false); return; }
    setBusy(false);
    if (r.ok) { setB(r.data); window.setTimeout(() => out.current?.focus(), 0); }
    else setErr(r.message);
  };

  if (agent === null) return null;
  const how = agent === "off"
    ? null
    : isStaticSite
      ? <>This online demo has no language model, so Brief me shows the brief written offline from the nine checks. Run <span className="mono">python server.py</span> with a model key for the live agent and the ask box.</>
    : agent.live
      ? <>A language model (<span className="mono">{agent.model}</span>{agent.fallbacks.length ? ", or a backup when it is busy" : null}) reads this firm's records in Relate through {agent.tools.length} read-only tools.</>
      : <>Written from the nine checks.</>;

  return (
    <section className="card stack-sm brief" aria-labelledby="brief-h">
      <div className="row" style={{ justifyContent: "space-between" }}>
        <h2 id="brief-h">Case brief</h2>
        <span className="badge outline">{isStaticSite ? "Written from the checks · the officer decides" : "Drafted by an agent · the officer decides"}</span>
      </div>
      {agent === "off" ? (
        <p className="small muted">The case agent runs next to the app: start it with <span className="mono">python server.py</span>.</p>
      ) : (
        <>
          <p className="small">
            {forGroup ? <>A brief on <a className="mono" href={`#/case/${firm}`}>{firm}</a>, the firm the request goes to. </> : null}
            {how} Every claim names the records it rests on; a claim citing a record that is not in the graph is dropped.
          </p>
          <div className="row">
            <button type="button" className="btn primary" onClick={() => run()} disabled={busy}>
              Brief me
            </button>
            {busy && (
              <>
                <span role="status" className="small">The agent is reading the graph… {secs} s</span>
                <button type="button" className="btn ghost" onClick={() => { stop.current?.abort(); setBusy(false); }}>Stop</button>
              </>
            )}
          </div>
          {!isStaticSite && <form className="brief-ask" onSubmit={(e) => { e.preventDefault(); run(q.trim() || EXAMPLE_Q); }}>
            <label className="field">
              Ask the agent about this firm
              <input type="text" value={q} maxLength={500} onChange={(e) => setQ(e.target.value)}
                placeholder={`e.g. ${EXAMPLE_Q}`} />
            </label>
            <button type="submit" className="btn" disabled={busy}>{q.trim() ? "Ask" : "Ask the example"}</button>
          </form>}
          {err && <p className="small" role="alert">{err}</p>}
          {b && <BriefOut b={b} at={out} />}
        </>
      )}
    </section>
  );
}

function BriefOut({ b, at }: { b: Brief; at: React.RefObject<HTMLDivElement> }) {
  const tools = b.steps.map((s) => s.tool);
  return (
    <div className="brief-out stack-sm" ref={at} tabIndex={-1} aria-label="The agent's brief">
      <p className="note-line">
        {b.mode === "agent"
          ? <>Drafted by <span className="mono">{b.model}</span> in {b.seconds} s{tools.length ? <> after {tools.length} read{tools.length === 1 ? "" : "s"}: {tools.map((t) => TOOL_WORDS[t] ?? t).join(", ")}</> : null}.</>
          : <>Offline brief from the nine checks{b.seconds ? ` (${b.seconds} s)` : ""}.</>}
        {b.tried.length > 0 && b.mode === "agent" ? " (backup model: the first was busy)" : ""}
        {b.kept ? " Shown again from the last brief." : ""}
      </p>
      {b.note && <p className="small brief-note">{b.note}</p>}
      {b.question && <p className="small"><strong>You asked:</strong> {b.question}</p>}
      {b.summary && <p><strong>In short</strong> (from the findings below): {b.summary}</p>}
      {b.findings.length > 0 && (
        <ol className="brief-findings">
          {b.findings.map((f, i) => <Finding key={i} text={f.text} refs={f.refs} records={b.records} />)}
        </ol>
      )}
      {b.dropped.length > 0 && (
        <p className="note-line">
          {b.dropped.length === 1 ? "1 claim was" : `${b.dropped.length} claims were`} dropped: {b.dropped.length === 1 ? "it cited" : "they cited"} records not in the graph
          ({b.dropped.flatMap((d) => d.unknownRefs ?? []).slice(0, 6).join(", ")}).
        </p>
      )}
      {b.next_steps.length > 0 && (
        <>
          <h3 className="h-small">What the officer could check next</h3>
          <ul className="brief-next">{b.next_steps.map((s, i) => <li key={i}>{s}</li>)}</ul>
        </>
      )}
    </div>
  );
}

function Finding({ text, refs, records }: { text: string; refs: string[]; records: Brief["records"] }) {
  const [open, setOpen] = useState<string | null>(null);
  const [all, setAll] = useState(false);
  const shown = all ? refs : refs.slice(0, REFS_SHOWN);
  return (
    <li className="stack-sm">
      <span>{text}</span>
      <span className="brief-refs">
        <span className="small muted">Records:</span>
        {shown.map((r) => (
          <button key={r} type="button" className={`brief-ref mono${open === r ? " on" : ""}`} aria-expanded={open === r}
            onClick={() => setOpen(open === r ? null : r)} title={`Show ${r}`}>
            {short(r, records[r])}
          </button>
        ))}
        {refs.length > REFS_SHOWN && (
          <button type="button" className="btn ghost brief-more" onClick={() => setAll(!all)} aria-expanded={all}>
            {all ? "fewer" : `+${refs.length - REFS_SHOWN} more`}
          </button>
        )}
      </span>
      {open && <RecordCard id={open} r={records[open]} />}
    </li>
  );
}

/** A citation's chip text: the id for a record, or "Rosa Lima → Elm Minerals" for a register row. */
function short(id: string, r?: BriefRecord): string {
  if (r?.link) return `${r.link.fromName ?? r.link.from} → ${r.link.toName ?? r.link.to}`;
  return id;
}

const ROLE: Record<string, string> = { PAID: "paid", DIRECTS: "directs", OWNS: "owns", HOLDS: "holds", LOCATED_AT: "is at", AGENT_FOR: "is agent for" };

function value(k: string, v: unknown): string {
  if (typeof v === "number") return /amount|value|total|tax|due|paid/i.test(k) ? `${v.toLocaleString("en", { maximumFractionDigits: 0 })} XTS` : v.toLocaleString("en");
  if (v == null || v === "") return "blank";
  return typeof v === "string" ? v : JSON.stringify(v);
}

function RecordCard({ id, r }: { id: string; r?: BriefRecord }) {
  if (!r) return <p className="small muted brief-card">{id}: no card for this record.</p>;
  const vals = Object.entries(r.values).filter(([k]) => k !== "currency");
  const link = (ref: string, name: string | null) =>
    FIRM_REF.test(ref) ? <a href={`#/case/${ref}`}>{name ?? ref} <span className="mono">{ref}</span></a> : <>{name ?? ref} <span className="mono">{ref}</span></>;
  return (
    <div className="brief-card">
      <p className="small"><strong>{r.kind}</strong>{r.kind === "Register row" ? null : <> <span className="mono">{id}</span></>}</p>
      {r.link && <p className="small">{link(r.link.from, r.link.fromName)} {ROLE[r.link.type] ?? r.link.type.toLowerCase()} {link(r.link.to, r.link.toName)}</p>}
      {vals.length > 0 && (
        <dl className="kv">
          {vals.map(([k, v]) => (
            <div key={k} style={{ display: "contents" }}><dt>{k}</dt><dd>{FIRM_REF.test(String(v)) ? <a className="mono" href={`#/case/${v}`}>{String(v)}</a> : value(k, v)}</dd></div>
          ))}
        </dl>
      )}
      {FIRM_REF.test(id) && <p className="small"><a href={`#/case/${id}`}>Open its case page</a></p>}
    </div>
  );
}
