import { usePart, whenShort } from "../parts";
import { useEffect, useRef, useState } from "react";
import { CASE_CLOSED, caseCopy, caseGuesses, decideGuess, refreshCopy, weighMatch, type CaseGuess, type CaseGuesses, type CaseMatches, type GuessFinding, type GuessRecord, type MatchReason, type MatchRow, type RuledPair } from "../data";
import { AgentError, AgentWait, useAgentCall, usageWords } from "../agentWait";

/** "4 Dec, 14:05" from an ISO time, in the reader's own time, as Decide shows it (parts.ts whenShort). */
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
function when(iso?: string | null): string {
  const m = /^(\d{4})-(\d\d)-(\d\d)(?:T(\d\d):(\d\d))?/.exec(iso ?? "");
  if (!m) return iso ?? "";
  if (!m[4]) return `${Number(m[3])} ${MONTHS[Number(m[2]) - 1]}`;
  return whenShort(iso);
}
const Q = (s: string | null | undefined) => `“${s ?? ""}”`;

type Kind = string;     // Person, Taxpayer or ForeignParty
const kindOfId = (id: string): Kind => id.startsWith("NV-T-") ? "Taxpayer" : id.startsWith("NV-P-") ? "Person" : "ForeignParty";
const ONE: Record<string, string> = { Person: "person", Taxpayer: "firm", ForeignParty: "party abroad" };
const TWO: Record<string, string> = { Person: "people", Taxpayer: "firms", ForeignParty: "parties abroad" };
const one = (k: Kind) => ONE[k] ?? "party abroad";
const two = (k: Kind) => TWO[k] ?? "parties abroad";

/** One suggestion as the card shows it, stored or not: a listed match (row), a stored guess (g), or both. */
interface Item { key: string; kind: "same" | "link"; type: string | null; entry: Kind; a: string; b: string; aName: string; bName: string;
  refs: string[]; whyNot: string[]; whyNotFrom: string[]; whatIf?: CaseGuess["whatIf"] | null;
  row?: MatchRow; g?: CaseGuess; linkage: boolean }

const pairKey = (a: string, b: string) => [a, b].sort().join("|");
export const ASK_KEY = (firm: string) => `tracelink.askAgent.${firm}`;

function fromRow(r: MatchRow, g?: CaseGuess): Item {
  return { key: pairKey(r.a, r.b), kind: "same", type: null, entry: r.kind, a: r.a, b: r.b,
    aName: r.aWritten ?? r.aName ?? r.a, bName: r.bWritten ?? r.bName ?? r.b, refs: r.refs,
    whyNot: g?.whyNot ?? r.whyNot, whyNotFrom: g?.whyNotFrom ?? r.whyNotFrom, whatIf: g?.whatIf ?? r.whatIf, row: r, g, linkage: true };
}

function fromGuess(g: CaseGuess): Item {
  return { key: g.kind === "same" ? pairKey(g.a, g.b) : `${g.a}>${g.type}>${g.b}`, kind: g.kind, type: g.type,
    entry: kindOfId(g.a), a: g.a, b: g.b, aName: g.aName ?? g.a, bName: g.bName ?? g.b, refs: g.refs,
    whyNot: g.whyNot ?? [], whyNotFrom: g.whyNotFrom ?? [], whatIf: g.whatIf, g, linkage: g.source === "linkage" };
}

/** The question a suggestion asks, as its title. */
function ask(it: Item): string {
  const { aName: a, bName: b } = it;
  if (it.kind === "same") return `Could ${a} and ${b} be the same ${one(it.entry)}?`;
  return ({
    DIRECTS: `Could ${a} also be a director of ${b}?`,
    OWNS: `Could ${a} own part of ${b}?`,
    HOLDS: `Could ${a} hold bank account ${it.b}?`,
    LOCATED_AT: `Could ${a} be at ${b}?`,
  } as Record<string, string>)[it.type ?? ""] ?? `Could ${a} be linked to ${b}?`;
}

/** The premise and condition the lead sentence starts with. */
function premise(it: Item): string {
  if (it.kind === "same") {
    if (it.entry === "Person") return "The register lists them as two people. If they are one person, ";
    if (it.entry === "Taxpayer") return "The register lists them as two firms. If they are one firm, ";
    return "The records list them as two parties abroad. If they are one, ";
  }
  return ({
    DIRECTS: `If ${it.aName} is also a director of ${it.bName}, `,
    OWNS: `If ${it.aName} owns part of ${it.bName}, `,
    HOLDS: `If ${it.aName} holds that account, `,
    LOCATED_AT: `If ${it.aName} is at that address, `,
  } as Record<string, string>)[it.type ?? ""] ?? `If ${it.aName} is linked to ${it.bName}, `;
}

const changes = (w?: CaseGuess["whatIf"] | null) => !!w && (w.added.length > 0 || w.gone.length > 0);

/** What changes if it is true, first: "If they are one person, check R4 would raise Heron Electrics and Cobalt Foods." */
function Lead({ it, busy, onWeigh }: { it: Item; busy: boolean; onWeigh?: () => void }) {
  const w = it.whatIf;
  if (!w) {
    return (
      <div className="stack-sm">
        <p className="sugg-lead">{it.kind === "same" ? premise(it).split(". ")[0] + "." : ""} Tracelink has not yet worked out what the nine checks would find if this were true.</p>
        {onWeigh && <div className="row"><button type="button" className="btn" disabled={busy} onClick={onWeigh}>See what the checks would find</button></div>}
      </div>
    );
  }
  const parts = [...w.added.map((h) => `check ${h.check} would raise ${h.names.join(" and ")}`),
                 ...w.gone.map((h) => `check ${h.check} would no longer raise ${h.names.join(" and ")}`)];
  const hits: [string, GuessFinding][] = [...w.added.map((h): [string, GuessFinding] => ["added", h]), ...w.gone.map((h): [string, GuessFinding] => ["gone", h])];
  return (
    <div className="stack-sm">
      <p className="sugg-lead">{premise(it)}{parts.length ? `${parts.join("; and ")}.` : "the nine checks find the same as now."}</p>
      {w.gone.length > 0 && <p className="small muted">Accepting it would close a question on this case.</p>}
      {hits.map(([side, h]) => (
        <div key={side + h.check + h.members.join("+")} className="stack-sm">
          <span className="badge outline brief-check-label"><span className="mono">{h.check}</span> · {h.title}</span>
          {h.why && <p className="small">{h.why}</p>}
        </div>
      ))}
    </div>
  );
}

/** "Show the Cypher" for the why-not lines: each line comes from one file in review/why-not/, run on the case copy. */
function WhyNotCypher({ from, queries }: { from: string[]; queries: Record<string, string> }) {
  if (!from.length) return null;
  return (
    <details className="hit-more">
      <summary>Show the Cypher</summary>
      <div className="stack-sm">
        <p className="small">
          Each line is one query in Tracelink's review/why-not folder, run on this case's copy with the two records as $a
          and $b. A query that returns no row adds no line.
        </p>
        {from.map((n) => (
          <div key={n} className="stack-sm">
            <p className="small"><code>review/why-not/{n}.cypher</code></p>
            <pre className="rel-cypher-code" tabIndex={0} aria-label={`Cypher of review/why-not/${n}.cypher`}>{queries[n]}</pre>
          </div>
        ))}
      </div>
    </details>
  );
}

const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);
const signed = (x: number) => `${x >= 0 ? "+" : "−"}${Math.abs(x).toFixed(2)}`;
const NOTHING = "Nothing in the copy argues against it; the records only hint at it.";
const TWO_PEOPLE = /^The register keeps them as two people/;     // the lead sentence already says it

/** Why they may be one, and why they may not, side by side. */
function WhyColumns({ it, queries }: { it: Item; queries: Record<string, string> }) {
  const reasons = it.row?.reasons ?? it.g?.matchReasons?.reasons ?? [];
  const against = it.whyNot.filter((x) => !TWO_PEOPLE.test(x) && x !== NOTHING);
  return (
    <div className="sugg-why">
      <div className="stack-sm">
        <p className="small"><strong>{it.kind === "same" ? "Why they may be one" : "Why it may hold"}</strong></p>
        {it.linkage ? (
          <ul className="small">
            {reasons.map((r) => (
              <li key={r.field}>{cap(r.field)}: {r.level}{r.field === "name" ? ` (${Q(it.aName)}, ${Q(it.bName)})` : ""}</li>
            ))}
          </ul>
        ) : (
          <p className="small">The agent's reason: {Q(it.g?.reason)}</p>
        )}
      </div>
      <div className="stack-sm">
        <p className="small"><strong>{it.kind === "same" ? "Why they may not" : "Why it may not"}</strong></p>
        <ul className="small">{(against.length ? against : [NOTHING]).map((w) => <li key={w}>{w}</li>)}</ul>
        <WhyNotCypher from={it.whyNotFrom.filter((n) => queries[n] && n !== "50-two-people")} queries={queries} />
      </div>
    </div>
  );
}

/** How strong is this match: each field's score, the starting point, the total. Closed by default. */
function Score({ it, line }: { it: Item; line: number }) {
  const reasons: MatchReason[] = it.row?.reasons ?? it.g?.matchReasons?.reasons ?? [];
  const start = it.row?.start ?? it.g?.matchReasons?.start ?? 0;
  const score = it.row?.weight ?? it.g?.matchWeight ?? 0;
  return (
    <details className="match-score">
      <summary>How strong is this match</summary>
      <div className="stack-sm">
        <p className="small">
          Record matching gives each field a score: agreement on a rare detail adds more than agreement on a common one.
          Two entries for one {one(it.entry)} are rare to begin with, so every pair starts below zero. A pair is listed at {line.toFixed(2)} or more.
        </p>
        <table className="match-why small">
          <caption className="sr-only">How the score adds up</caption>
          <tbody>
            {reasons.map((r) => (
              <tr key={r.field}><th scope="row">{cap(r.field)}</th><td>{r.level}</td><td className="num">{signed(r.weight)}</td></tr>
            ))}
            <tr><th scope="row">Starting point</th><td>two entries for one {one(it.entry)} are rare</td><td className="num">{signed(start)}</td></tr>
            <tr className="match-total"><th scope="row">Score</th><td></td><td className="num">{score.toFixed(2)}</td></tr>
          </tbody>
        </table>
        {it.g?.reasonBy === "model" && <p className="small">In words, written by the AI agent: {Q(it.g.reason)}</p>}
      </div>
    </details>
  );
}

/** A record in words, for the list the officer opens. */
export function recWords(rec: GuessRecord | undefined): string {
  if (!rec) return "Not in the case copy";
  const label = rec.values.label;
  if (rec.links?.length) {
    const l = rec.links[0];
    const verb = ({ DIRECTS: "director of", OWNS: "owner of part of", HOLDS: "holder of", LOCATED_AT: "registered at" } as Record<string, string>)[l.type];
    return verb ? `${l.fromName ?? l.from}, ${verb} ${l.toName ?? l.to}` : `${rec.kind}: ${l.fromName ?? l.from} → ${l.toName ?? l.to}`;
  }
  if (rec.kind === "Person" && label) return `${label}, a person on the company register`;
  if (rec.kind === "Taxpayer" && label) return `${label}, a firm on the taxpayer register`;
  if (rec.kind === "ForeignParty" && label) return `${label}, a party abroad`;
  if (rec.kind === "BankAccount") return `Bank account${label ? ` held as ${label}` : ""}`;
  if (rec.values.amount) return `${rec.kind}, ${Number(rec.values.amount).toLocaleString("en-US")} ${rec.values.currency ?? ""}`.trim();
  return label ? `${label}, ${rec.kind.toLowerCase()}` : rec.kind;
}

/** Values kept for search or for the copy's own bookkeeping, not what the record says: not shown on the card. */
const HIDDEN = new Set(["nameKeys", "pulledFrom", "pulledAt", "pulledSha256"]);

function RecordValues({ rec }: { rec: GuessRecord | undefined }) {
  if (!rec) return null;
  const vals = Object.entries(rec.values).filter(([k]) => !HIDDEN.has(k));
  return (
    <div className="sugg-card small">
      {rec.links?.map((l, i) => <p key={i}>{l.fromName ?? l.from} <span className="mono">{l.type}</span> {l.toName ?? l.to}</p>)}
      {vals.length > 0 && (
        <dl className="guess-vals">
          {vals.map(([k, v]) => <div key={k}><dt>{k === "label" ? "Name on the register" : k}</dt><dd>{v}</dd></div>)}
        </dl>
      )}
      {rec.values.pulledFrom && <p className="muted">Pulled into this case's copy from the office store because record matching reached it.</p>}
    </div>
  );
}

const ENTRY = new Set(["Person", "Taxpayer", "ForeignParty"]);
const nounFor = (refs: string[], records: Record<string, GuessRecord>) =>
  refs.every((r) => ENTRY.has(records[r]?.kind ?? ""))
    ? `${refs.length} register entr${refs.length === 1 ? "y" : "ies"}` : `${refs.length} record${refs.length === 1 ? "" : "s"}`;

/** The records a suggestion rests on: one closed toggle; opened, each record once, in words, each opening its card. */
function Records({ refs, records, seen, onSeen, need }: { refs: string[]; records: Record<string, GuessRecord>; seen: string[];
  onSeen: (id: string) => void; need: boolean }) {
  const [shown, setShown] = useState(false);
  const [open, setOpen] = useState<string | null>(null);
  const pc = usePart();
  const n = refs.filter((r) => seen.includes(r)).length;
  const count = !need ? "" : n === 0 ? (refs.length === 2 ? " · open both to accept" : ` · open all ${refs.length} to accept`)
    : n === refs.length ? (refs.length === 2 ? " · both opened" : " · all opened") : ` · ${n} of ${refs.length} opened`;
  return (
    <div className="stack-sm">
      <button type="button" className="brief-cites sugg-cites" aria-expanded={shown} onClick={() => { setShown(!shown); if (shown) setOpen(null); }}>
        Rests on {nounFor(refs, records)}{count}
      </button>
      {shown && (
        <ul className="brief-reflist">
          {refs.map((r) => (
            <li key={r}>
              <button type="button" className={`brief-ref sugg-ref${open === r ? " on" : ""}`} aria-expanded={open === r}
                onClick={() => { setOpen(open === r ? null : r); onSeen(r); pc?.markSeen(r); }}>
                <span>{recWords(records[r])}</span><span className="mono brief-ref-id">{r}</span>
              </button>
              {open === r && <RecordValues rec={records[r]} />}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

const verbNot: Record<string, string> = { DIRECTS: "does not direct", OWNS: "does not own part of", HOLDS: "does not hold", LOCATED_AT: "is not at" };

/** A decided suggestion: who, when, their reason, and what the ledger now holds. */
function Decided({ it }: { it: Item }) {
  const g = it.g!;
  const rejected = g.status === "rejected";
  const who = g.decidedBy === "officer on this computer" ? "you" : g.decidedBy;
  const holds = it.kind === "same" ? `${it.aName} is not ${it.bName}` : `${it.aName} ${verbNot[it.type ?? ""] ?? "is not linked to"} ${it.bName}`;
  return (
    <div className={`guess-decided ${g.status}`} role="note">
      <p className="small"><strong>{rejected ? "Rejected" : "Accepted"} by {who}, {when(g.decidedAt)}:</strong> {Q(g.decisionReason)}</p>
      {rejected ? (
        <p className="small">The review ledger now holds: {holds}. This is a fact about two records, not a mark against anyone.{" "}
          {it.linkage ? "Neither record matching nor the agent can suggest this pair again" : "The agent cannot suggest it again"}, on this case or any other.</p>
      ) : (
        <p className="small">Written to the review ledger. It stays a suggestion on this case copy; the register itself does not change.</p>
      )}
    </div>
  );
}

/** One suggestion: the question, what changes if it is true, why and why not, the records, and the decision. */
function Suggestion({ firm, it, line, records, queries, open, busy, onWeigh, onData }: { firm: string; it: Item; line: number;
  records: Record<string, GuessRecord>; queries: Record<string, string>; open: boolean; busy: boolean;
  onWeigh?: (a: string, b: string) => Promise<string | null>; onData: (d: CaseGuesses) => void }) {
  const [seen, setSeen] = useState<string[]>([]);
  const [reason, setReason] = useState("");
  const [working, setWorking] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [changed, setChanged] = useState<{ id: string; state: string }[] | null>(null);
  const partCtx = usePart();
  const g = it.g;
  const decided = g?.status === "accepted" || g?.status === "rejected";
  const left = it.refs.filter((r) => !seen.includes(r)).length;
  const hid = `sugg-${it.key.replace(/[^A-Za-z0-9]+/g, "-")}`;
  const strong = it.linkage ? (it.row?.weight ?? g?.matchWeight ?? 0) >= line : null;
  const scripted = !it.linkage && !!g?.by.startsWith("scripted");
  const send = async (decision: "accept" | "reject") => {
    setWorking(true); setErr(null);
    let id = g?.guessId ?? null;
    if (!id && onWeigh) id = await onWeigh(it.a, it.b);
    if (!id) { setWorking(false); return; }
    const r = await decideGuess(firm, { guessId: id, decision, reason, seen });
    setWorking(false);
    if (r.ok) { setChanged(null); onData(r.data); partCtx?.reload(); return; }   // pd1: Hand over's counts follow
    setErr(r.message);
    setChanged(r.changed ?? null);
  };
  const getChanges = async () => {
    setWorking(true);
    const r = await refreshCopy(firm);
    if (!r.ok) { setWorking(false); setErr(r.message); return; }
    partCtx?.reload();
    const d = await caseGuesses(firm);
    setWorking(false);
    setSeen([]); setChanged(null); setErr(null);
    if (d.ok) onData(d.data);
  };
  const hint = left === 0 ? (!reason.trim() ? "Write a reason to decide." : "")
    : it.refs.length === 2 ? (left === 2 ? "Open both records to accept." : "Open the other record to accept.")
    : `Open the ${left === it.refs.length ? "" : "other "}${left} record${left === 1 ? "" : "s"} to accept.`;
  const accept = it.kind === "same" ? `Accept: one ${one(it.entry)}` : "Accept";
  const reject = it.kind === "same" ? `Reject: two ${two(it.entry)}` : "Reject";
  return (
    <article className="stack-sm guess" data-source={it.linkage ? "linkage" : "agent"} data-pair={it.key} aria-labelledby={`${hid}-h`}>
      <h4 id={`${hid}-h`} tabIndex={-1} className="sugg-title">
        {decided && it.kind === "same" ? `${it.aName} and ${it.bName}: ${g!.status === "rejected" ? `two ${two(it.entry)}` : `one ${one(it.entry)}`}` : ask(it)}
      </h4>
      {strong !== null && !decided && (
        <span className="badge outline sugg-strength">{strong ? "Strong match" : "Weak match: below the line set before the run"}</span>
      )}
      {!decided && g?.sentBackReason && (
        <p className="small guess-back">Sent back from Decide{g.sentBackAt ? `, ${when(g.sentBackAt).replace(/,.*$/, "")}` : ""}: {Q(g.sentBackReason)}</p>
      )}
      {!it.linkage && !decided && (
        <p className="small muted">{scripted ? "Written in advance for this demo (no AI model is set up)." : "Suggested by the AI agent."}</p>
      )}
      {decided ? <Decided it={it} /> : <>
        <Lead it={it} busy={busy || working} onWeigh={onWeigh && !g && open ? () => { void onWeigh(it.a, it.b); } : undefined} />
        <WhyColumns it={it} queries={queries} />
      </>}
      {it.linkage && <Score it={it} line={line} />}
      <Records refs={it.refs} records={records} seen={seen} need={!decided && open} onSeen={(r) => setSeen((s) => s.includes(r) ? s : [...s, r])} />
      {decided && g && <p className="note-line sugg-id"><span className="mono">{g.guessId}</span></p>}
      {!decided && open && (
        <form className="guess-decide stack-sm" onSubmit={(e) => e.preventDefault()}>
          <label className="field small" htmlFor={`${hid}-why`}>Your reason, one line (needed to accept or reject)</label>
          <input id={`${hid}-why`} type="text" value={reason} maxLength={240} onChange={(e) => setReason(e.target.value)}
            placeholder={it.kind === "same" ? "e.g. same date of birth on both entries" : "e.g. the register shows no such director"} />
          <div className="row">
            <button type="button" className="btn" disabled={busy || working || left > 0 || !reason.trim()} aria-describedby={`${hid}-hint`} onClick={() => send("accept")}>{accept}</button>
            <button type="button" className="btn" disabled={busy || working || !reason.trim()} aria-describedby={`${hid}-hint`} onClick={() => send("reject")}>{reject}</button>
            <span id={`${hid}-hint`} className="small muted">{hint}</span>
          </div>
          {it.kind === "same" && (
            <p className="note-line">A rejection holds for every case: the pair is not suggested again anywhere, and other cases show it as judged here. An acceptance holds on this case.</p>
          )}
          {err && (
            <div role="alert" className="small guess-warn">
              {changed ? <>
                <strong>Records changed since the copy:</strong> {changed.map((c) => recWords(records[c.id])).join(", ")}. The decision waits.{" "}
                <button type="button" className="btn" onClick={getChanges} disabled={working}>Get changes</button>
              </> : err}
            </div>
          )}
        </form>
      )}
    </article>
  );
}

/** Two entries, maybe one: record matching's pairs in the case copy (tracelink/matches.cypher). No AI. */
function Matches({ firm, m, gs, records, queries, open, onData, cutoff = true }: { firm: string; m: CaseMatches; gs: CaseGuess[];
  records: Record<string, GuessRecord>; queries: Record<string, string>; open: boolean; onData: (d: CaseGuesses) => void;
  /** pd1: the match cutoff is Prepare's tool; a case in Decide does not show it. */
  cutoff?: boolean }) {
  const [cut, setCut] = useState(String(m.cutoff));
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { setCut(String(m.cutoff)); }, [m.cutoff]);
  const list = async (c: number | null) => {
    setBusy(true); setErr(null);
    const r = await caseGuesses(firm, false, undefined, undefined, c);
    setBusy(false);
    if (r.ok) onData(r.data); else setErr(r.message);
  };
  const weigh = async (a: string, b: string): Promise<string | null> => {
    setBusy(true); setErr(null);
    const r = await weighMatch(firm, a, b, m.cutoff);
    setBusy(false);
    if (r.ok) { onData(r.data); return r.data.added ?? null; }
    setErr(r.message);
    return null;
  };
  const stored = new Map(gs.filter((g) => g.source === "linkage").map((g) => [pairKey(g.a, g.b), g]));
  const items = m.rows.map((r) => fromRow(r, stored.get(pairKey(r.a, r.b))));
  const listed = new Set(items.map((i) => i.key));
  for (const g of stored.values()) if (!listed.has(pairKey(g.a, g.b))) items.push(fromGuess(g));
  const isDecided = (it: Item) => !!it.g && it.g.status !== "proposed";
  const rank = (it: Item) => it.whatIf && [...it.whatIf.added, ...it.whatIf.gone].some((h) => h.members.includes(firm)) ? 0
    : changes(it.whatIf) ? 1 : isDecided(it) ? 2 : !it.whatIf ? 3 : 4;
  items.sort((x, y) => rank(x) - rank(y));
  const quiet = items.filter((it) => it.whatIf && !changes(it.whatIf) && !isDecided(it));
  const loud = items.filter((it) => !quiet.includes(it));
  const here = new Set(gs.map((g) => pairKey(g.a, g.b)));
  const ruled: RuledPair[] = (m.ruled ?? []).filter((r) => !here.has(pairKey(r.a, r.b)));
  const off = m.cutoff !== m.default;
  const show = (it: Item) => (
    <Suggestion key={it.key} firm={firm} it={it} line={m.default} records={records} queries={queries} open={open} busy={busy}
      onWeigh={weigh} onData={onData} />
  );
  return (
    <div className="stack-sm matches" aria-busy={busy}>
      <h3 id="match-h" className="sugg-h3">Two entries, maybe one</h3>
      <p className="small muted">Found by record matching, which compares register entries field by field. No AI.</p>
      {err && <p role="alert" className="small guess-warn">{err}</p>}
      {items.length === 0 && !off && (
        <p className="small">Record matching found no two entries in this case that may be one person, firm or party abroad.</p>
      )}
      {loud.map(show)}
      {quiet.length > 0 && (
        <details className="match-quiet">
          <summary>{quiet.length} more possible match{quiet.length === 1 ? "" : "es"} change{quiet.length === 1 ? "s" : ""} nothing the checks find</summary>
          <div className="stack-sm">{quiet.map(show)}</div>
        </details>
      )}
      {ruled.length > 0 && (
        <details className="match-ruled">
          <summary>{ruled.length} pair{ruled.length === 1 ? "" : "s"} ruled out by an officer</summary>
          <ul className="small">
            {ruled.map((r) => (
              <li key={pairKey(r.a, r.b)}>{r.aName ?? r.a} and {r.bName ?? r.b} are two {two(r.kind)}, ruled on {when(r.at).replace(/,.*$/, "")}{r.reason ? `: ${Q(r.reason)}` : "."}</li>
            ))}
          </ul>
        </details>
      )}
      {cutoff && <details className="match-line" open={off || undefined}>
        <summary>Change which pairs are listed</summary>
        <div className="stack-sm">
          <p className="small">
            Record matching lists a pair when its score is {m.default.toFixed(2)} or more. That line was set before anyone saw the
            results. You can move it for your own view; no record changes.
          </p>
          <form className="row match-cut" onSubmit={(e) => { e.preventDefault(); const n = Number(cut); if (Number.isFinite(n)) void list(n); }}>
            <label className="field small" htmlFor={`${firm}-cut`}>Lowest score listed</label>
            <input id={`${firm}-cut`} type="number" inputMode="decimal" step={0.25} min={m.floor} max={30} value={cut}
              onChange={(e) => setCut(e.target.value)} style={{ width: "7em" }} />
            <button type="submit" className="btn" disabled={busy}>Show pairs</button>
            {off && <button type="button" className="btn" disabled={busy} onClick={() => void list(null)}>Back to {m.default.toFixed(2)}</button>}
          </form>
          <div role="status" className="small">
            {m.rows.length === 0 ? `No pair in this case scores ${m.cutoff} or more.`
              : `${m.rows.length} pair${m.rows.length === 1 ? " scores" : "s score"} ${m.cutoff} or more.`}
          </div>
        </div>
      </details>}
    </div>
  );
}

/** Links the register may be missing: record matching's pairs and the agent's suggested links, each a question the
 * officer decides. Suggestions are never records; Tracelink, not the agent, works out what each would change. */
export function GuessesCard({ firm, judging = true, agentHere = true }: { firm: string;
  /** pd1: false outside Prepare — the suggestions are shown read-only and the agent is not asked from here. */
  judging?: boolean;
  /** pd1: false inside Decide's "Not yet judged" fold, whose card carries the agent button at its foot. */
  agentHere?: boolean }) {
  const [d, setD] = useState<CaseGuesses | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let live = true;
    setD(null);
    setErr(null);
    // The case page opens the copy as it loads; if this asks first, open it here too (opening twice keeps one copy),
    // so the record-matching pairs in the copy are listed without asking the agent.
    caseGuesses(firm).then(async (r) => {
      if (live && r.ok && r.data.copy === "none" && (await caseCopy(firm, "open")).ok) r = await caseGuesses(firm);
      if (!live) return;
      if (r.ok) setD(r.data);
      else setErr(r.message);
    });
    // Closed on the page (4zv): the copy is sealed now, so list again (no more asking or deciding).
    const closed = (e: Event) => { if ((e as CustomEvent).detail === firm) caseGuesses(firm).then((r) => { if (live && r.ok) setD(r.data); }); };
    window.addEventListener(CASE_CLOSED, closed);
    return () => { live = false; window.removeEventListener(CASE_CLOSED, closed); };
  }, [firm]);

  const call = useAgentCall();
  const askAgent = async () => {
    setBusy(true);
    setErr(null);
    const { ticket, signal } = call.start();
    const r = await caseGuesses(firm, true, ticket, signal);
    call.done();
    setBusy(false);
    if (r.ok) setD(r.data);
    else setErr(r.message);
  };
  const keepRun = (x: CaseGuesses) => setD((old) => ({ ...x, run: old?.run }));

  // pd1 §5: asking the agent from a case in Decide first returns the case to Prepare (one confirmation), so its
  // suggestions are judged before the officer acts. Prepare's card then asks, once, as it opens.
  const pc = usePart();
  const inDecide = !judging && agentHere && pc?.st?.part === "decide" && pc.st.copy === "open";
  const [confirm, setConfirm] = useState(false);
  const askBtn = useRef<HTMLButtonElement>(null);
  const [moving, setMoving] = useState(false);
  const [moveErr, setMoveErr] = useState<string | null>(null);
  const returnAndAsk = async () => {
    if (!pc) return;
    setMoving(true); setMoveErr(null);
    const r = await pc.move({ action: "agent" });
    setMoving(false);
    if (!r.ok) { setMoveErr(r.message); return; }
    try { sessionStorage.setItem(ASK_KEY(firm), "1"); } catch { /* the officer presses Ask in Prepare instead */ }
    pc.say("Returned to Prepare. The AI agent is reading the case copy.");
    history.replaceState(null, "", location.hash.replace(/\?.*$/, ""));
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  };
  useEffect(() => {
    if (!judging || !d || d.copy !== "open" || busy) return;
    let asked = false;
    try { asked = sessionStorage.getItem(ASK_KEY(firm)) === "1"; sessionStorage.removeItem(ASK_KEY(firm)); } catch { /* none */ }
    if (asked) void askAgent();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [judging, d?.copy, firm]);

  const run = d?.run;
  const gs = d?.guesses ?? [];
  const agentGs = gs.filter((g) => g.source !== "linkage");     // record-matching suggestions are not the agent's
  const live = !!d?.agent?.live;
  const isRuled = (x: { error: string }) => x.error.startsWith("an officer ruled");
  const keyOf = (x: { kind: string; a: string; b: string }) => x.kind === "same" ? pairKey(x.a, x.b) : `${x.a}>${x.b}`;
  const shownPairs = new Set(gs.filter((g) => g.status === "rejected").map(keyOf));
  const blocked = run?.refused.filter(isRuled).filter((x) => !shownPairs.has(keyOf(x))) ?? [];
  const other = run?.refused.filter((x) => !isRuled(x)) ?? [];
  const scriptedNow = run ? run.mode === "scripted" : agentGs.length ? agentGs.every((g) => g.by.startsWith("scripted")) : !live;
  const status = run?.fallback
    ? (run.note?.startsWith("No model answered") ? "The AI model did not answer, so these were written in advance for this demo."
      : "The AI model gave no suggestions, so these were written in advance for this demo.")
    : run && run.made.length === 0 && agentGs.length === 0
      ? (run.mode === "scripted" ? "No AI model is set up for this demo, and no suggestion was written in advance for this case."
        : "The agent found no missing link it could support with records.")
    : agentGs.length > 0
      ? (scriptedNow ? "No AI model is set up for this demo, so these were written in advance for this case." : "Drafted by an AI agent from this case's records.")
    : live ? "The AI agent reads this case's copy and suggests a director, owner, account or address the register may lack."
    : "No AI model is set up for this demo; the agent's suggestions here were written in advance.";
  const records = d?.records ?? {};
  const queries = d?.whyNotQueries ?? {};
  return (
    <section className="card stack-sm" aria-labelledby="guess-h" aria-busy={busy}>
      <div className="sugg-head">
        <h2 id="guess-h" style={{ fontSize: 20 }}>Links the register may be missing</h2>
        <span className="badge outline">A suggestion · the officer decides</span>
      </div>
      <p className="small">
        Two entries that may be one person or firm, and links the records hint at. Each is a question for you to decide, not a finding.
      </p>
      <details className="how">
        <summary>How this works</summary>
        <p className="small">
          Record matching compares entries on the company register field by field, with no AI, and lists pairs that may be one
          person, firm or party abroad. The AI agent, when one is set up, may suggest a director, owner, account or address the
          register does not show. Either way, Tracelink, not the agent, works out what the nine checks would find if it were true.
          You open the records and decide. A rejected pair or link is kept as a fact about two records and is never suggested
          again. Every decision is added to the review ledger{d?.ledger?.file === "cases/ledger.jsonl" ? <> (<span className="mono">cases/ledger.jsonl</span>)</> : d?.ledger ? ` (${d.ledger.file})` : ""}; nothing in it is changed or removed.
        </p>
      </details>
      {!judging && d?.copy === "open" && <p className="small muted">Links are judged in Prepare; here they are shown as they stand.</p>}
      {d?.matches && <Matches firm={firm} m={d.matches} gs={gs} records={records} queries={queries} open={d.copy === "open" && judging} onData={keepRun}
        cutoff={judging || !pc?.st?.part || pc.st.copy === "sealed"} />}

      <div className="stack-sm sugg-agent">
        <h3 className="sugg-h3">Links the agent suggests</h3>
        {err && <AgentError message={err} busy={busy} onRetry={askAgent} />}
        {d && d.copy !== "sealed" && judging && (
          <div className="row">
            <button type="button" className="btn" onClick={askAgent} disabled={busy}>
              {agentGs.length || run ? "Ask the AI agent again" : "Ask the AI agent for missing links"}
            </button>
            {busy && <AgentWait call={call} doing="The agent is reading the case copy…" />}
          </div>
        )}
        {inDecide && d && !confirm && (
          <div className="row">
            <button ref={askBtn} type="button" className="btn" onClick={() => setConfirm(true)}>Ask the AI agent for missing links</button>
          </div>
        )}
        {inDecide && confirm && (
          <div className="stack-sm agent-return" role="group" aria-label="Return to Prepare and ask">
            <p className="small">This returns the case to Prepare, so its suggestions are judged before the officer acts.</p>
            <div className="row">
              <button type="button" className="btn primary" onClick={returnAndAsk} disabled={moving} autoFocus>{moving ? "Returning…" : "Return to Prepare and ask"}</button>
              <button type="button" className="btn" onClick={() => { setConfirm(false); setTimeout(() => askBtn.current?.focus(), 0); }} disabled={moving}>Cancel</button>
            </div>
            {moveErr && <p className="small" role="alert">{moveErr}</p>}
          </div>
        )}
        {d?.copy === "sealed" && <p className="small muted">The case is closed and its copy sealed: no more suggestions can be added.</p>}
        {d && !busy && <p className="sugg-status" role="status">{status}{run && usageWords(run.usage) ? ` This run: ${usageWords(run.usage)}.` : ""}</p>}
        {agentGs.map((g) => (
          <Suggestion key={g.guessId} firm={firm} it={fromGuess(g)} line={d?.matches?.default ?? 0} records={records} queries={queries}
            open={d?.copy === "open" && judging} busy={busy} onData={keepRun} />
        ))}
        {blocked.length > 0 && (
          <div role="note" className="small guess-blocked">
            {blocked.map((x, i) => <p key={i}>Tracelink refused the agent's suggestion: {x.error}</p>)}
          </div>
        )}
        {other.length > 0 && (
          <details>
            <summary className="small">{other.length} suggestion{other.length === 1 ? "" : "s"} not kept</summary>
            <ul className="plain small stack-sm" style={{ marginTop: 6 }}>
              {other.map((x, i) => <li key={i}>{x.error}</li>)}
            </ul>
          </details>
        )}
      </div>
      <p className="note-line">Every decision is added to the review ledger; nothing in it is changed or removed.</p>
    </section>
  );
}
