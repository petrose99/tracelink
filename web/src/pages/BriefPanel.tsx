import { LETTER_BLOCKS } from "../letter";
import { RoleNote } from "../roleSwitch";
import { createContext, useContext, useEffect, useRef, useState } from "react";
import { Arrows } from "../components";
import { openRoute, routeHref } from "../routeLink";
import { isStaticSite } from "../relate/client";
import { useClaimPoint } from "../claimPoint";
import { useCaseClosed } from "../caseClosed";
import { usePart } from "../parts";
import { AgentError, AgentWait, useAgentCall, usageWords } from "../agentWait";
import { FIRM_REF, checkSources, loadBrief, loadGraphHealth, type AgentInfo, type Brief, type BriefAsk, type BriefRecord, type BriefRun, type WritingHit,
  type BriefRunStep, type BriefSection, type SourceCheck, OFFICE_CHANGED } from "../data";

const TOOL_WORDS: Record<string, string> = {
  schema: "what is in the graph", taxpayer: "the firm's register entry", money: "its bank payments",
  run_checks: "the nine checks", record: "a record", cypher: "its own Cypher query",
};

/** "Brief me": the case agent reads this firm's records in Relate (read-only tools) and drafts a brief. Every claim
 * names its records, each one opens on the record itself, and a claim citing a record not in the graph is dropped
 * before it is shown. The agent prepares; the officer decides. */
/** Asked when the officer presses Ask with the box empty, so the button always does something (4p). */
const EXAMPLE_Q = "do these firms pay each other?";

/** The one firm a brief is about (none on a group case): its lines that name another party get "See the route" (4zz). */
const RouteFirm = createContext<string | null>(null);

/** The party a brief line links the firm to: another firm it names or cites (the app's firm ids), else the holder a
 * register entry it cites names ("company-register:<firm>:<holder>"). */
export function routeFrom(firm: string, text: string, refs: string[]): string | null {
  const firmId = new RegExp(FIRM_REF.source.replace(/^\^|\$$/g, ""), "g");
  const firms = [text, ...refs].flatMap((x) => [...x.matchAll(firmId)].map((m) => m[0])).filter((x) => x !== firm);
  if (firms.length) return firms[0];
  const held = refs.map((r) => r.split(":")).filter((x) => x.length >= 3 && x[1] === firm).map((x) => x[x.length - 1]);
  return held.find((x) => x && x !== firm) ?? null;
}

export function BriefPanel({ firm, forGroup, locked = false }: { firm: string; forGroup: boolean; locked?: boolean }) {
  const [agent, setAgent] = useState<AgentInfo | null | "off">(null);
  const call = useAgentCall();
  const busy = call.busy;
  const [b, setB] = useState<Brief | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [q, setQ] = useState("");
  const last = useRef<{ question?: string; again?: boolean }>({});
  const out = useRef<HTMLDivElement>(null);
  const cp = useClaimPoint();
  const setShared = cp?.setBrief;
  const closed = !!useCaseClosed()?.sealed;   // 4zv: a closed case shows the brief it was closed on, and runs nothing new
  useEffect(() => { setShared?.(b); }, [b, setShared]);

  useEffect(() => {
    if (isStaticSite) { setAgent({ live: false, model: null, fallbacks: [], tools: [] }); return; }
    loadGraphHealth().then((a) => setAgent(a.state === "ok" && a.data.agent ? a.data.agent : "off"), () => setAgent("off"));
  }, []);
  const { stop } = call;
  useEffect(() => {
    setB(null); setErr(null); setQ("");
    return () => stop();
  }, [firm, stop]);

  const run = async (question?: string, again = false) => {
    last.current = { question, again };
    const { ticket, signal } = call.start();
    setErr(null);
    const r = await loadBrief(firm, question, signal, { ticket, again });
    if (signal.aborted && !r.ok && r.message === "Stopped.") return;
    call.done();
    if (r.ok) {
      setB(r.data); window.setTimeout(() => out.current?.focus(), 0);
      if (r.data.officeChanges?.count) window.dispatchEvent(new CustomEvent(OFFICE_CHANGED, { detail: firm }));
    }
    else setErr(r.message);
  };

  if (agent === null) return null;
  // sh1 §4.6: with no model key (and on the no-install demo) the Ask heading stays, with one line saying what it needs.
  const askNeeds = !closed && agent !== "off" && (isStaticSite || !agent.live) && (
    <div className="ask-needs" id="ask-needs">
      <h3 className="h-small">Ask the agent about this firm</h3>
      <p className="small muted">
        {isStaticSite
          ? "Asking the agent needs the installed app with a model key."
          : <>Asking the agent needs a model key. Set <span className="mono">LLM_API_KEY</span> and restart the server; the README says how.</>}
      </p>
    </div>);
  const askForm = !closed && agent !== "off" && !isStaticSite && agent.live && (<form className="brief-ask" onSubmit={(e) => { e.preventDefault(); run(q.trim() || EXAMPLE_Q); }}>
            <p className="small muted" id="ask-scope">
              The agent answers only through {agent.questions?.length ?? "a few"} fixed questions on the records
              {agent.questions?.length ? <> ({agent.questions.slice(0, 3).map((x) => x.toLowerCase()).join("; ")}; …)</> : null}.
              Its answer is a draft to check, never part of the information request.
            </p>
            <label className="field">
              Ask the agent about this firm
              <input type="text" value={q} maxLength={500} onChange={(e) => setQ(e.target.value)}
                placeholder={`e.g. ${EXAMPLE_Q}`} aria-describedby="ask-scope" />
            </label>
            <button type="submit" className="btn" disabled={busy || locked}>{q.trim() ? "Ask" : "Ask the example"}</button>
          </form>);
  const how = agent === "off"
    ? null
    : isStaticSite
      ? <>This online demo has no language model, so Brief me shows the brief written offline from the nine checks. Run <span className="mono">python server.py</span> with a model key for the live agent and the ask box.</>
    : agent.live
      ? <>A language model (<span className="mono">{agent.model}</span>{agent.fallbacks.length ? ", or a backup when it is busy" : null}) reads this firm's records in Relate through {agent.tools.length} read-only tools.</>
      : <>Written from the nine checks.</>;

  return (
    <RouteFirm.Provider value={forGroup ? null : firm}>
    <section className="card stack-sm brief" aria-labelledby="brief-h">
      <div className="row" style={{ justifyContent: "space-between" }}>
        <h2 id="brief-h">Case brief</h2>
        <span className="badge outline">A draft · the officer decides</span>
      </div>
      {agent === "off" ? (
        <p className="small muted">The case agent runs next to the app: start it with <span className="mono">python server.py</span>.</p>
      ) : (
        <>
          <p className="small">
            {forGroup ? <>A brief on <a className="mono" href={`#/case/${firm}`}>{firm}</a>, the firm the request goes to: what</> : "What"} our records show, what the firm may say, and what to ask it, every line with the records it rests on.
          </p>
          <div className="row">
            {/* One action: after a kept brief (still shown below) it asks the agent again. */}
            {b?.kept && b.question == null && !closed ? (
              <button type="button" id="brief-me" className="btn primary" onClick={() => run(undefined, true)} disabled={busy || locked} aria-describedby={locked ? "brief-locked" : undefined}>
                Brief me again
              </button>
            ) : (
              <button type="button" id="brief-me" className="btn primary" onClick={() => run()} disabled={busy || locked} aria-describedby={locked ? "brief-locked" : undefined}>
                Brief me
              </button>
            )}
            {busy && (
              <>
                <AgentWait call={call} doing="The agent is reading the graph…" />
                <button type="button" className="btn ghost" onClick={stop}>Stop</button>
              </>
            )}
          </div>
          {locked && <RoleNote id="brief-locked" needed="officer" doing="ask for a case brief" />}
          {closed && <p className="note-line">This case is closed: Brief me shows the brief it was closed on, and nothing new runs on it.</p>}
          <details className="how">
            <summary>How this works</summary>
            <p className="small">
              {how} Every line names the records it rests on and is checked against them: a line citing a record that is not in
              the graph, or stating an amount, date, payer or register link its records do not show, is removed.
            </p>
          </details>
          {!b && (askForm || askNeeds)}
          {err && <AgentError message={err} busy={busy} onRetry={() => run(last.current.question, last.current.again)} />}
          {b && (b.question != null
            ? <AskOut b={b} at={out} onAsk={(x) => { setQ(x); run(x); }} />
            : <BriefOut b={b} at={out} live={agent.live} />)}
          {b && (askForm || askNeeds)}
        </>
      )}
    </section>
    </RouteFirm.Provider>
  );
}

const PART: Record<BriefSection, string> = {
  findings: "What our records show", may_say: "What the firm may say", ask: "What to ask the firm",
};

/** The "What to ask the firm" part as text for an information request (agent/request.py request_text). */
export function requestText(asks: BriefAsk[], firm: string, name?: string | null): string {
  const out = [`Information request to ${name ? `${name} (${firm})` : firm}`, "",
    "Please answer the questions below and send the documents listed.", ""];
  asks.forEach((a, i) => {
    out.push(`${i + 1}. ${a.question}`, `   Records concerned: ${a.refs.join(", ")}`);
    for (const d of a.documents) out.push(`   - ${d}`);
    out.push("");
  });
  return out.join("\n").trimEnd() + "\n";
}

/** The one muted line above a brief (4zw): who wrote it, in words. Which model was busy goes into "How the agent
 * worked"; a failed model run never opens the brief with a fault. */
function StatusLine({ b, live }: { b: Brief; live: boolean }) {
  const checked = "Each line was checked against the records it cites.";
  const said = b.mode === "agent"
    ? `Drafted by an AI agent from this firm's records. ${checked}`
    : isStaticSite || !live
      ? `This demo has no AI model, so this brief is written straight from the nine checks. ${checked}`
      : (b.run?.usage?.answered ?? 0) === 0
        ? `The AI model did not answer this time, so this brief is written straight from the nine checks. ${checked}`
        : `The AI model's lines did not match their records, so this brief is written straight from the nine checks. ${checked}`;
  // pd1 §4: a brief kept from before the hand-over does not include what Prepare judged (4zm's reuse rule with the
  // hand-over counted as a change).
  const handed = usePart()?.st?.prepared?.at;
  const before = !!(b.kept && b.keptAt && handed && Date.parse(b.keptAt) < Date.parse(handed));
  return (
    <p className="brief-status">
      {before ? <><strong>Made before the hand-over; run it again to include the judged links.</strong> </>
        : b.kept && b.keptAt ? <>Written {shortWhen(b.keptAt)}; the records have not changed since. </> : null}{said}
    </p>
  );
}

function BriefOut({ b, at, live }: { b: Brief; at: React.RefObject<HTMLDivElement>; live: boolean }) {
  const maySay = b.may_say ?? [];
  const asks = b.ask ?? [];
  const mk = marksOf(b);
  const main = b.findings.map((f, i) => ({ f, i })).filter((x) => !x.f.context);
  const context = b.findings.map((f, i) => ({ f, i })).filter((x) => x.f.context);
  const gone = b.dropped.length;
  return (
    <div className="brief-out stack-sm" ref={at} tabIndex={-1} aria-label="The agent's brief">
      <StatusLine b={b} live={live} />
      {b.officeChanges && b.officeChanges.count > 0 && (
        <p className="small brief-note">
          {b.officeChanges.count === 1 ? "One record was" : `${b.officeChanges.count.toLocaleString("en-GB")} records were`} added or changed in the office
          store since this case was copied. This brief did not read {b.officeChanges.count === 1 ? "it" : "them"}.
          {b.officeChanges.sealed ? " The case copy is sealed, so they stay out." : " Pull them in from the case copy card, then Brief me again."}
        </p>
      )}
      {b.summary && <p className="brief-short"><strong>In short:</strong> {b.summary}</p>}
      <WordingMark hits={mk.get("summary:0")} />

      <section className="brief-part stack-sm" aria-labelledby="bp-show">
        <h3 className="h-small" id="bp-show"><span className="brief-num" aria-hidden="true">1</span>{PART.findings}</h3>
        {main.length > 0 && <PointHint />}
        {main.length > 0
          ? <ol className="brief-findings">{main.map(({ f, i }) => <Finding key={i} pkey={`findings:${i}`} part="findings" wording={mk.get(`findings:${i}`)} text={f.text} check={f.check} checkName={f.checkName} refs={f.refs} records={b.records} />)}</ol>
          : <p className="small muted">{context.length ? "No check fired on this firm." : "No check fired on this firm, and it shares nothing with another firm."}</p>}
        {context.length > 0 && (
          <details className="brief-context">
            <summary>Other firms linked to {b.name ?? "this firm"} where no check fired ({context.length})</summary>
            <div className="stack-sm">
              <p className="small muted">Shown for context. On their own these links raise no question.</p>
              <ul className="brief-findings brief-may">{context.map(({ f, i }) => <Finding key={i} pkey={`findings:${i}`} part="findings" wording={mk.get(`findings:${i}`)} text={f.text} refs={f.refs} records={b.records} />)}</ul>
            </div>
          </details>
        )}
      </section>

      {(maySay.length > 0 || b.findings.length > 0) && (
        <section className="brief-part stack-sm" aria-labelledby="bp-say">
          <h3 className="h-small" id="bp-say"><span className="brief-num" aria-hidden="true">2</span>{PART.may_say}</h3>
          <p className="small muted">Lawful reasons the firm may give. They are possibilities, not findings.</p>
          {maySay.length > 0
            ? <ul className="brief-findings brief-may">{maySay.map((f, i) => <Finding key={i} pkey={`may_say:${i}`} part="may_say" wording={mk.get(`may_say:${i}`)} text={f.text} refs={f.refs} records={b.records} />)}</ul>
            : <p className="small muted">None drafted for these records.</p>}
        </section>
      )}

      {asks.length > 0 && (
        <section className="brief-part stack-sm" aria-labelledby="bp-ask">
          <h3 className="h-small" id="bp-ask"><span className="brief-num" aria-hidden="true">3</span>{PART.ask}</h3>
          <p className="small muted">These go into the information request. Edit them before it is sent.</p>
          <ol className="brief-findings">
            {asks.map((a, i) => (
              <Finding key={i} pkey={`ask:${i}`} part="ask" wording={mk.get(`ask:${i}`)} text={a.question} refs={a.refs} records={b.records}>
                {a.documents.length > 0 && (
                  <div className="small"><span className="muted">Documents to ask for:</span>
                    <ul className="brief-docs">{a.documents.map((d, j) => <li key={j}>{d}</li>)}</ul>
                  </div>
                )}
              </Finding>
            ))}
          </ol>
          <RequestText text={requestText(asks.filter((_, i) => !(mk.get(`ask:${i}`) ?? []).some((h) => h.rule === LETTER_BLOCKS)), b.ref, b.name)} />
        </section>
      )}

      <details className="brief-trust">
        <summary><span>How this brief was checked <span className="muted">· {gone
          ? `${gone} line${gone === 1 ? "" : "s"} removed: ${gone === 1 ? "its records" : "their records"} did not bear ${gone === 1 ? "it" : "them"} out`
          : "every line matched its records"}</span></span></summary>
        <div className="stack-sm">
          <FactCheck b={b} />
          <WritingCheck b={b} />
          <AgentSteps b={b} />
          {b.next_steps.length > 0 && (
            <>
              <h3 className="h-small">Also worth checking</h3>
              <ul className="brief-next">{b.next_steps.map((s, i) => <li key={i}>{s}</li>)}</ul>
            </>
          )}
          <SourcesCheck b={b} />
        </div>
      </details>
    </div>
  );
}

/** An answer to "Ask the agent" (4zp): labelled as an AI draft (a lead to check, not a finding) with the model and
 * the time; the lines the records bear out, each with its records; or, when the records do not answer the question,
 * that plainly, what is missing and the nearest fixed questions. Never offered for the information request. */
function AskOut({ b, at, onAsk }: { b: Brief; at: React.RefObject<HTMLDivElement>; onAsk: (q: string) => void }) {
  const na = b.notAnswered;
  const when = b.answeredAt ? new Date(b.answeredAt).toLocaleString([], { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : null;
  const ran = b.steps.filter((s) => s.said);
  const mk = marksOf(b);
  return (
    <div className="brief-out stack-sm" ref={at} tabIndex={-1} aria-label="The agent's answer">
      <p className="note-line">
        <span className="badge amber">AI draft</span>{" "}
        A lead to check, not a finding{b.model ? <>, answered by <span className="mono">{b.model}</span></> : null}
        {when ? ` at ${when}` : ""}{b.seconds ? ` in ${b.seconds} s` : ""}. It never goes into the information request.
      </p>
      <p className="small"><strong>You asked:</strong> {b.question}</p>
      {na ? (
        <section className="brief-part stack-sm ask-none" aria-labelledby="ask-none-h">
          <h3 className="h-small" id="ask-none-h">{na.says}.</h3>
          <p className="small">{na.why.charAt(0).toUpperCase() + na.why.slice(1)}.</p>
          {na.missing && <p className="small"><span className="muted">What would answer it:</span> {na.missing}</p>}
          {na.suggest.length > 0 && (
            <>
              <p className="small muted">Questions the records can answer:</p>
              <ul className="ask-suggest">
                {na.suggest.map((x) => <li key={x}><button type="button" className="btn" onClick={() => onAsk(x)}>{x}</button></li>)}
              </ul>
            </>
          )}
        </section>
      ) : (
        <section className="brief-part stack-sm" aria-labelledby="ask-show">
          {b.summary && <p><strong>In short</strong> (from the records below): {b.summary}</p>}
          <WordingMark hits={mk.get("summary:0")} />
          <h3 className="h-small" id="ask-show">What the records show</h3>
          <PointHint />
          <ol className="brief-findings">{b.findings.map((f, i) => <Finding key={i} pkey={`findings:${i}`} wording={mk.get(`findings:${i}`)} text={f.text} refs={f.refs} records={b.records} />)}</ol>
          {b.missing && <p className="small"><span className="muted">Not in the records:</span> {b.missing}</p>}
        </section>
      )}
      {ran.length > 0 && <p className="small"><span className="muted">Fixed questions run on the records:</span> {ran.map((x) => x.said).join("; ")}.</p>}
      {(b.checked?.claims ?? 0) > 0 && <FactCheck b={b} />}
      {!na && <WritingCheck b={b} />}
      <AgentSteps b={b} />
      {!na && <SourcesCheck b={b} />}
    </div>
  );
}

/** What a router's answer means, in plain words (agent/procedures/brief.yaml routes). */
const ROUTE_WORDS: Record<string, string> = {
  passed: "every line matched its records", fix: "some lines did not match their records, so they go back once to be fixed",
  stop: "no line held up against its records", else: "some fixed lines still did not match their records",
  "model failed": "the model gave no usable answer",
};

/** Ask's routers (agent/procedures/ask.yaml), by router and answer. */
const ASK_ROUTE_WORDS: Record<string, string> = {
  "after_pick:tools": "code runs the picked questions", "after_pick:else": "no fixed question fits, so it is not answered",
  "after_read:yes": "the model words the answer", "after_read:else": "nothing came back to answer from",
  "after_guard:answered": "the lines that held up go to the officer", "after_guard:else": "no line held up, so it is not answered",
};

function took(ms: number): string {
  return ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(ms < 10000 ? 1 : 0)} s`;
}

/** The step's own one-line result, without the step name a failure moved on to. */
function said(s: BriefRunStep): string {
  if (s.summary.includes("no language model is set up")) return "No language model is set up here, so the model did not write a draft.";
  const m = s.summary.match(/^no usable answer \((.*)\)/);
  if (m) return `No usable answer: ${m[1]}.`;
  return s.summary.charAt(0).toUpperCase() + s.summary.slice(1) + ".";
}

/** "How the agent worked" (4zo): Brief me walks the same short list of steps on every case. The list shows which steps
 * this run took (with their time and how many records each read), greys the ones it did not need, and a step can be
 * picked to light up the records it read in the case drawing (on a phone: to list them). */
function AgentSteps({ b }: { b: Brief }) {
  const cp = useClaimPoint();
  if (!b.run || !b.procedure) return null;
  const run = b.run;
  const byStep = new Map(run.steps.map((s) => [s.step, s]));
  const shown = b.procedure.steps.filter((s) => s.kind !== "router");
  const order = b.procedure.steps.map((s) => s.name);
  /** The router right after a step, if this run went through it: its decision in words. */
  const words = (router: string, when: string) => ASK_ROUTE_WORDS[`${router}:${when}`] ?? ROUTE_WORDS[when] ?? null;
  const then = (name: string, s: BriefRunStep): string | null => {
    if (s.route) return words(name, s.route.when);
    const nxt = order[order.indexOf(name) + 1];
    const r = nxt ? byStep.get(nxt) : undefined;
    return r?.route && b.procedure!.steps.find((x) => x.name === nxt)?.kind === "router" ? words(nxt, r.route.when) : null;
  };
  const isAsk = b.procedure.name === "ask";
  const tools = b.steps.map((s) => s.tool);
  const calls = run.modelCalls;
  return (
    <details className="how agent-steps-box">
      <summary>How the agent worked <span className="muted">· {calls === 0 ? "no model call" : `${calls} model call${calls === 1 ? "" : "s"}`} · {took(run.ms)}</span></summary>
      <p className="small">
        {isAsk
          ? "Ask runs the same steps for every question: the model only picks fixed questions, code runs them on the records, and the model words the answer from what they returned. Steps in grey were not needed this time."
          : "Brief me runs the same steps on every case, and the model only writes from the records the first step read. Steps in grey were not needed this time."} This run is kept with the case{b.trace?.kept && b.trace.file ? <> (<span className="mono">{b.trace.file}</span>)</> : null}.
        {cp ? (cp.wide ? " Pick a step to light up the records it read in the drawing." : " Pick a step to list the records it read.") : null}
      </p>
      {b.trace && !b.trace.kept && b.trace.why && <p className="small muted">Not kept: {b.trace.why}.</p>}
      {b.mode === "agent" && b.model && <p className="small">Drafted by <span className="mono">{b.model}</span>{b.seconds ? ` in ${b.seconds} s` : ""}{tools.length ? <> after {tools.length} read{tools.length === 1 ? "" : "s"}: {tools.map((t) => TOOL_WORDS[t] ?? t).join(", ")}</> : null}.</p>}
      {b.tried.length > 0 && <p className="small">Models asked: {b.tried.map((t) => `${t.model}, ${triedWords(t.error)}`).join("; ")}.</p>}
      {usageWords(run.usage) && <p className="small">This run: {usageWords(run.usage)}.</p>}
      <OfficeLine run={run} kept={!!b.trace?.kept} />
      <ol className="agent-steps">
        {shown.map((p, i) => {
          const s = byStep.get(p.name);
          const label = p.label ?? p.name;
          if (s && s.summary.includes("no language model is set up")) {
            return (
              <li key={p.name} className="agent-step off">
                <span className="agent-step-n" aria-hidden="true">{i + 1}</span>
                <span><span className="agent-step-label">{label}</span> <span className="small"> · skipped: no language model here</span></span>
              </li>
            );
          }
          if (!s) {
            return (
              <li key={p.name} className="agent-step off">
                <span className="agent-step-n" aria-hidden="true">{i + 1}</span>
                <span><span className="agent-step-label">{label}</span> <span className="small"> · not needed this run</span></span>
              </li>
            );
          }
          const key = `step:${p.name}`;
          const pressed = cp?.pinned?.key === key;
          const reads = s.read.length;
          const after = s.summary.includes("no language model is set up") ? null : then(p.name, s);
          const body = (
            <>
              <span className="agent-step-label">{label}</span>
              <span className="small agent-step-meta"> · {took(s.ms)}{reads ? ` · ${reads} record${reads === 1 ? "" : "s"}` : ""}</span>
              <span className="small agent-step-said">{said(s)}{after ? ` Then: ${after}.` : ""}</span>
            </>
          );
          return (
            <li key={p.name} className={`agent-step${pressed ? " claim-lit" : ""}`}>
              <span className="agent-step-n" aria-hidden="true">{i + 1}</span>
              <div className="stack-sm">
                {cp && reads > 0 ? (
                  <button type="button" className={`claim-point${pressed ? " on" : ""}`} aria-pressed={pressed}
                    title={cp.wide ? "Light up the records this step read in the drawing" : "List the records this step read"}
                    onClick={() => { cp.setPinned(pressed ? null : { key, text: label, refs: s.read }); if (pressed) cp.setHover(null); }}>
                    {body}
                  </button>
                ) : <div>{body}</div>}
                {pressed && !cp?.wide && <ClaimRecords refs={s.read} records={b.records} step />}
              </div>
            </li>
          );
        })}
      </ol>
      {b.procedure.query && (
        <details className="hit-more">
          <summary>Show the Cypher</summary>
          <div className="stack-sm">
            <p className="small">
              The steps and the moves between them are nodes and links in Relate. After each step the agent asks this
              query which step may come next; a move the graph does not hold cannot happen.
            </p>
            <pre className="rel-cypher-code" tabIndex={0} aria-label="Cypher: which step comes next">{b.procedure.query}</pre>
          </div>
        </details>
      )}
    </details>
  );
}

/** Why a model was not used, in words: "HTTP 429" is the day's request limit. */
function triedWords(e: string): string {
  return /HTTP 429/.test(e) ? "too many requests today (HTTP 429)" : e;
}

/** Where the records came from (4zr): the office store, and which cited records were copied into this case's file.
 * Nothing on the static site, which reads one file in the browser. */
function OfficeLine({ run, kept }: { run: BriefRun; kept: boolean }) {
  const o = run.office;
  if (!o || !o.engine || o.engine === "Relate file") return null;
  const store = o.engine === "demo file" ? "the office store (here the demo file)" : `the office store (${o.engine})`;
  const n = o.pulled.length;
  const s = (k: number) => (k === 1 ? "" : "s");
  return (
    <p className="small agent-office">
      {n > 0
        ? <>{n} record{s(n)} read from {store} {n === 1 ? "was" : "were"} not in this case's copy, so {n === 1 ? "it was" : "they were"} pulled into it before the check, with the time and a fingerprint of what {n === 1 ? "it" : "they"} said: <span className="mono">{o.pulled.slice(0, 4).join(", ")}{n > 4 ? ", …" : ""}</span>.</>
        : <>Records read from {store}.{kept ? " None needed copying into this case: every record the brief cites was already in its copy." : ""}</>}
    </p>
  );
}

/** One quiet line saying the brief's lines can be pointed at (4y). */
function PointHint() {
  const cp = useClaimPoint();
  if (!cp?.wide) return null;
  return <p className="small muted point-hint">Point at a line to light up its records in the drawing.</p>;
}

/** "N claims checked against the records": every line's facts were compared with the records it cites (agent/facts.py)
 * before the officer saw it; the lines removed are listed with their part and the reason. */
function FactCheck({ b }: { b: Brief }) {
  const c = b.checked;
  const gone = b.dropped;
  if (!c && !gone.length) return null;
  return (
    <section className="brief-part stack-sm brief-facts" aria-labelledby="bp-facts">
      <h3 className="h-small" id="bp-facts">
        {c ? `${c.claims} claim${c.claims === 1 ? "" : "s"} checked against the records` : "Checked against the records"}
      </h3>
      <p className="small">
        {c ? <>{c.kept === c.claims ? <>All {c.claims} kept: </> : <>{c.kept} kept, {c.claims - c.kept} removed: </>}
          every record they cite is in the store, and every amount, date, payment and register link they state matches those records ({c.facts} fact{c.facts === 1 ? "" : "s"} checked).</> : null}
      </p>
      {c?.query && (
        <details className="hit-more">
          <summary>Show the Cypher</summary>
          <div className="stack-sm">
            <p className="small">
              For each line, Relate lists every amount the records it cites show: each record's own amounts, and the
              totals of its payments, customs values, invoices and unpaid tax. An amount the line states must be within
              1% of one of these.
            </p>
            <pre className="rel-cypher-code" tabIndex={0} aria-label="Cypher: the amounts a line's records show">{c.query}</pre>
          </div>
        </details>
      )}
      {gone.length > 0 && (
        <ul className="brief-checked">
          {gone.map((d, i) => (
            <li key={i} className="gone">
              <span className="small muted">{b.question != null ? (d.isSummary ? "Removed from the answer’s summary" : "Removed from the answer") : <>Removed from “{PART[d.section] ?? d.section}”</>}</span>
              {(d.text || d.question) && <span className="small">{d.text || d.question}</span>}
              <span className="small"><strong>Why:</strong> {d.reason}.</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

/** 4zs: lines whose words break a writing rule, by "section:index" (from the BREAKS links Relate made). */
function marksOf(b: Brief): Map<string, WritingHit[]> {
  const m = new Map<string, WritingHit[]>();
  for (const h of b.trace?.writing?.hits ?? []) {
    const k = `${h.section}:${h.index}`;
    m.set(k, [...(m.get(k) ?? []), h]);
  }
  return m;
}

/** Under a line: which writing rules its words break, and why. A mark, never a removal. */
function WordingMark({ hits }: { hits?: WritingHit[] }) {
  if (!hits?.length) return null;
  return (
    <p className="small wording-mark">
      <span className="badge amber">Wording</span>{" "}
      {hits.map((h, i) => <span key={h.rule}>{i ? " " : ""}{h.title}. {h.reason}</span>)}
    </p>
  );
}

/** 4zs: the writing check. The rules are nodes in Relate and one Cypher query links each line to the rules it breaks. */
function WritingCheck({ b }: { b: Brief }) {
  const w = b.trace?.writing;
  if (!w || !w.texts) return null;
  const lines = new Set(w.hits.map((h) => `${h.section}:${h.index}`)).size;
  return (
    <section className="brief-part stack-sm brief-facts" aria-labelledby="bp-wording">
      <h3 className="h-small" id="bp-wording">Wording checked against {w.rules} writing rules</h3>
      <p className="small">
        {lines ? <>{lines} of {w.texts} lines marked. </> : <>No line breaks a rule ({w.texts} checked). </>}
        A mark asks you to reread the line; it never removes or rewrites it. The check reads words only: whether a
        line is specific and cites the right records is the records check above.
      </p>
      <details className="hit-more">
        <summary>Show the Cypher</summary>
        <div className="stack-sm">
          <p className="small">
            The rules (version {w.version}) are nodes in {w.alone ? "a throwaway Relate graph" : "this case's copy"}, and
            this query links each line to the rules it breaks.
          </p>
          <pre className="rel-cypher-code" tabIndex={0} aria-label="Cypher of the writing check">{w.query}</pre>
          {!w.alone && (
            <>
              <p className="small">Which rules the agent breaks most, over every run kept in this case's copy:</p>
              <pre className="rel-cypher-code" tabIndex={0} aria-label="Cypher: rules broken most">{w.most}</pre>
            </>
          )}
        </div>
      </details>
    </section>
  );
}

/** The information request, ready to copy: the officer edits it before it goes anywhere. */
function RequestText({ text }: { text: string }) {
  const [said, setSaid] = useState<string | null>(null);
  const box = useRef<HTMLTextAreaElement>(null);
  const copy = async () => {
    try { await navigator.clipboard.writeText(text); setSaid("Copied. Edit it before it goes to the firm."); }
    catch { box.current?.select(); setSaid("Selected: press Ctrl+C (or ⌘C) to copy."); }
  };
  return (
    <details className="brief-request">
      <summary>Information request text</summary>
      <div className="stack-sm">
        <textarea ref={box} readOnly value={text} rows={Math.min(14, text.split("\n").length + 1)} aria-label="Information request text" />
        <div className="row">
          <button type="button" className="btn" onClick={copy}>Copy the request</button>
          <span className="small" role="status">{said}</span>
        </div>
      </div>
    </details>
  );
}

/** A claim citing a record that does not exist, sent through the same check as the brief's own lines, so the officer
 * sees how it is removed. It is never part of the brief. */
const DEMO_REF = "PAY-99999";
const DEMO_TEXT = `The firm paid 50,000 XTS to an undeclared party (payment ${DEMO_REF}).`;

interface CheckedLine { part: string; text: string; refs: string[]; demo?: boolean; why?: string }

/** "Check the brief's sources": every record the brief cites is opened again from the store (server.py's Relate, or
 * Relate in this browser on the static site), plus one labelled demonstration claim citing a record that is not there. */
function SourcesCheck({ b }: { b: Brief }) {
  const [res, setRes] = useState<SourceCheck | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const lines: CheckedLine[] = [
    ...b.findings.map((f) => ({ part: PART.findings, text: f.text, refs: f.refs })),
    ...(b.may_say ?? []).map((f) => ({ part: PART.may_say, text: f.text, refs: f.refs })),
    ...(b.ask ?? []).map((a) => ({ part: PART.ask, text: a.question, refs: a.refs })),
    { part: PART.findings, text: DEMO_TEXT, refs: [DEMO_REF], demo: true },
    ...(b.demo ? [{ part: PART.findings, text: b.demo.text, refs: b.demo.refs, demo: true, why: b.demo.reason }] : []),
  ];
  useEffect(() => { setRes(null); setErr(null); }, [b]);
  const run = async () => {
    setBusy(true); setErr(null);
    const r = await checkSources(lines.flatMap((l) => l.refs));
    setBusy(false);
    if (r.ok) setRes(r.data); else setErr(r.message);
  };
  const found = new Map((res?.records ?? []).map((r) => [r.id, r]));
  const cited = new Set(lines.filter((l) => !l.demo).flatMap((l) => l.refs));
  const n = res ? res.records.filter((r) => r.found && cited.has(r.id)).length : 0;
  const nCited = cited.size;
  return (
    <section className="brief-part stack-sm brief-check" aria-labelledby="bp-check">
      <h3 className="h-small" id="bp-check">{b.question != null ? "Check the answer's sources" : "Check the brief's sources"}</h3>
      <p className="small muted">Opens every record the {b.question != null ? "answer" : "brief"} cites, and two made-up claims, to show that the checks remove a claim its records do not bear out.</p>
      <div className="row">
        <button type="button" className="btn" onClick={run} disabled={busy}>{res ? "Check again" : "Check the sources"}</button>
        {busy && <span className="small" role="status">Opening the records…</span>}
      </div>
      {err && <p className="small" role="alert">{err}</p>}
      {res && (
        <div className="stack-sm" role="status">
          <p className="small"><strong>{n === nCited ? `All ${nCited} records the brief cites were found` : `${n} of ${nCited} cited records found`}</strong>{" "}
            in {res.engine}, {res.ms} ms; the made-up record was not{b.demo ? ", and the made-up amount did not match its records" : ""}.</p>
          <ul className="brief-checked">
            {lines.map((l, i) => {
              const missing = l.refs.filter((r) => !found.get(r)?.found);
              const madeUp = l.demo ? " This claim was made up to show the check; it is not part of the brief." : "";
              const kinds = countKinds(l.refs.map((r) => found.get(r)?.kind).filter((k): k is string => !!k));
              return (
                <li key={i} className={missing.length || l.why ? "gone" : "ok"}>
                  {l.demo && <span className="badge amber">Demonstration</span>}
                  <span className="small muted">{l.part}</span>
                  <span className="small">{l.text}</span>
                  <span className="small">
                    {missing.length
                      ? <><strong>Removed:</strong> <span className="mono">{missing.join(", ")}</span> {missing.length === 1 ? "is" : "are"} not in the store.{madeUp}</>
                      : l.why
                      ? <><strong>Removed:</strong> its records are in the store, but it {l.why}.{madeUp}</>
                      : <><strong>Kept:</strong> {l.refs.length === 1 ? "its record" : `its ${l.refs.length} records`} opened ({kinds}).</>}
                  </span>
                </li>
              );
            })}
          </ul>
        </div>
      )}
    </section>
  );
}

const KIND_WORD: Record<string, [string, string]> = {
  Payment: ["bank payment", "bank payments"], Declaration: ["customs declaration", "customs declarations"],
  "Register row": ["register entry", "register entries"], Invoice: ["invoice", "invoices"], Return: ["tax return", "tax returns"],
  LedgerEntry: ["taxpayer account entry", "taxpayer account entries"], ForeignParty: ["foreign party", "foreign parties"],
  ClearingAgent: ["clearing agent", "clearing agents"], Taxpayer: ["taxpayer", "taxpayers"], Person: ["person", "people"],
  BankAccount: ["bank account", "bank accounts"], Address: ["address", "addresses"],
};

function kindParts(kinds: string[]): string[] {
  const m = new Map<string, number>();
  for (const k of kinds) m.set(k, (m.get(k) ?? 0) + 1);
  return [...m].map(([k, v]) => `${v} ${(KIND_WORD[k] ?? [k.toLowerCase(), k.toLowerCase()])[v === 1 ? 0 : 1]}`);
}

export function countKinds(kinds: string[]): string {
  return kindParts(kinds).join(", ");
}

/** "2 register entries and 6 bank payments". */
function kindsAnd(kinds: string[]): string {
  const p = kindParts(kinds);
  return p.length < 2 ? p.join("") : `${p.slice(0, -1).join(", ")} and ${p[p.length - 1]}`;
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
/** "1 Feb 2025" (day) or "Feb 2012" (month) from an ISO date, without the browser's locale. */
function dateWords(v: unknown, day = true): string | null {
  const m = typeof v === "string" ? v.match(/^(\d{4})-(\d{2})(?:-(\d{2}))?/) : null;
  if (!m) return null;
  const mon = MONTHS[Number(m[2]) - 1];
  return day && m[3] ? `${Number(m[3])} ${mon} ${m[1]}` : `${mon} ${m[1]}`;
}

const whole = (v: unknown) => typeof v === "number" ? v.toLocaleString("en", { maximumFractionDigits: 0 }) : String(v ?? "");

/** A cited record in words (4zw): "Rosa Lima, director of Elm Minerals, since Feb 2012". `id` is false when the
 * words already carry the id or it is a long key (register entries). */
export function recordWords(id: string, r?: BriefRecord): { text: string; id: boolean } {
  if (!r) return { text: `record ${id}`, id: false };
  const v = r.values, l = r.link;
  const label = typeof v.label === "string" ? v.label : null;
  if (r.kind === "Register row" && l) {
    const since = dateWords(v.validFrom, false);
    return { text: `${l.fromName ?? l.from}, ${l.type === "OWNS" ? "owner" : "director"} of ${l.toName ?? l.to}${since ? `, since ${since}` : ""}`, id: false };
  }
  if (r.kind === "Payment" && l) {
    const on = dateWords(v.valueDate ?? v.date);
    return { text: `${l.fromName ?? l.from} paid ${l.toName ?? l.to} ${whole(v.amount)} XTS${on ? ` on ${on}` : ""}`, id: true };
  }
  if (r.kind === "Declaration") {
    const on = dateWords(v.dateRegistered);
    return { text: `${v.importerName ?? "The importer"} imported ${whole(v.units)} units at ${whole(v.unitValue)} XTS each${on ? ` on ${on}` : ""}`, id: true };
  }
  if (r.kind === "ClearingAgent" && label) return { text: `${label}, clearing agent`, id: true };
  if (r.kind === "ForeignParty" && label) return { text: `${label}, a firm abroad`, id: true };
  if (r.kind === "Taxpayer" && label) return { text: `${label}, register entry`, id: true };
  if (label) return { text: `${label}, ${(KIND_WORD[r.kind]?.[0] ?? r.kind.toLowerCase())}`, id: true };
  return { text: `${KIND_WORD[r.kind]?.[0] ?? r.kind.toLowerCase()} ${id}`, id: false };
}

const CITES: Record<BriefSection, string> = { findings: "Rests on", may_say: "Check against", ask: "About" };
const CHECK_LEAD = /^(R[1-9]) ([^:]+): /;

/** One line of the brief (4zw). A check's line carries the check as a label above it. On wide screens the line is the
 * control: hover or focus lights its records in the drawing, a press pins them. Below it, one closed toggle names its
 * records by kind; opened, it pins the line and lists every record once, in words, each opening its card. */
function Finding({ pkey, part = "findings", text, check, checkName, refs, records, wording, children }: { pkey: string; part?: BriefSection; text: string; check?: string; checkName?: string; refs: string[]; records: Brief["records"]; wording?: WritingHit[]; children?: React.ReactNode }) {
  const [open, setOpen] = useState<string | null>(null);
  const [cites, setCites] = useState(false);
  const cp = useClaimPoint();
  let code = check, name = checkName, line = text;
  const lead = !check ? text.match(CHECK_LEAD) : null;
  if (lead) { code = lead[1]; name = lead[2]; line = text.slice(lead[0].length); }
  const me = { key: pkey, text, refs };
  const pressed = cp?.pinned?.key === pkey;
  const lit = pressed || cp?.hover?.key === pkey;
  const hoverOn = () => cp?.setHover(me);
  const hoverOff = () => { if (cp?.hover?.key === pkey) cp.setHover(null); };
  const toggle = () => {
    const now = !cites;
    setCites(now);
    if (cp) { if (now) cp.setPinned(me); else if (pressed) { cp.setPinned(null); cp.setHover(null); } }
    if (!now) setOpen(null);
  };
  const routeFirm = useContext(RouteFirm);
  const from = routeFirm ? routeFrom(routeFirm, text, refs) : null;
  const kinds = kindsAnd(refs.map((r) => records[r]?.kind).filter((k): k is string => !!k)) || `${refs.length} record${refs.length === 1 ? "" : "s"}`;
  return (
    <li className={`stack-sm${lit ? " claim-lit" : ""}`}>
      {code && <span className="badge outline brief-check-label"><span className="mono">{code}</span> · {name}</span>}
      {cp?.wide ? (
        <button type="button" className={`claim-point${pressed ? " on" : ""}`} aria-pressed={pressed}
          title="Light up its records in the drawing"
          onClick={() => { cp.setPinned(pressed ? null : me); if (pressed) cp.setHover(null); }}
          onMouseEnter={hoverOn} onMouseLeave={hoverOff} onFocus={hoverOn} onBlur={hoverOff}>
          <Arrows text={line} />
        </button>
      ) : <span><Arrows text={line} /></span>}
      <WordingMark hits={wording} />
      {routeFirm && from && (part === "findings" || part === "ask") && (
        <a className="brief-route small" href={routeHref(routeFirm, from)} onClick={(e) => openRoute(e, routeFirm, from)}>See the route</a>
      )}
      {children}
      {refs.length > 0 && (
        <button type="button" className="brief-cites" aria-expanded={cites} onClick={toggle}>
          {CITES[part]} {kinds}
        </button>
      )}
      {cites && (
        <ul className="brief-reflist">
          {refs.map((r) => {
            const w = recordWords(r, records[r]);
            return (
              <li key={r}>
                <button type="button" className={`brief-ref${open === r ? " on" : ""}`} aria-expanded={open === r}
                  onClick={() => setOpen(open === r ? null : r)}>
                  <span>{w.text}</span>{w.id && <span className="mono brief-ref-id">{r}</span>}
                </button>
                {open === r && <RecordCard id={r} r={records[r]} />}
              </li>
            );
          })}
        </ul>
      )}
    </li>
  );
}

/** On a phone the drawing is small, so a pressed line lists the records it cites, in words. */
function ClaimRecords({ refs, records, step }: { refs: string[]; records: Brief["records"]; step?: boolean }) {
  return (
    <div className="claim-recs small" role="region" aria-label={step ? "The records this step read" : "The records this line cites"}>
      <p className="muted">{step ? "This step read" : "This line rests on"} {countKinds(refs.map((r) => records[r]?.kind).filter((k): k is string => !!k)) || `${refs.length} records`}:</p>
      <ul>
        {refs.map((r) => {
          const c = records[r];
          const amt = c?.values.amount, when = c?.values.date ?? c?.values.validFrom ?? c?.values.period;
          return (
            <li key={r}>
              <span className="muted">{c ? (KIND_WORD[c.kind]?.[0] ?? c.kind.toLowerCase()) : "record"}</span>{" "}
              <span className="mono">{short(r, c)}</span>
              {typeof amt === "number" ? <>, {value("amount", amt)}</> : null}
              {when != null && when !== "" ? <>, {String(when)}</> : null}
            </li>
          );
        })}
      </ul>
    </div>
  );
}

/** A citation's chip text: the id for a record, or "Rosa Lima → Elm Minerals" for a register row. */
function short(id: string, r?: BriefRecord): string {
  if (r?.link) return `${r.kind === "Payment" ? `${id} · ` : ""}${r.link.fromName ?? r.link.from} → ${r.link.toName ?? r.link.to}`;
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
      <p className="small"><strong>{r.kind === "Register row" ? "Register entry" : r.kind}</strong>{r.kind === "Register row" ? null : <> <span className="mono">{id}</span></>}</p>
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

/** "4 Dec, 14:05" in the officer's time zone. */
function shortWhen(iso: string): string {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso
    : d.toLocaleString([], { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}
