import { useEffect, useId, useRef, useState, type KeyboardEvent } from "react";
import { runCypher, type CypherAnswer } from "../data";
import { CHEAT, KIND_MEANS, PRACTICE, STARTERS, TYPE_MEANS } from "../cypherTeach";
import { PHONE_MEDIA } from "../graphStyle";

/* The Cypher box on the demo graph page (map #147; owner decisions 1 Dec 2026). The analyst types Cypher as in Neo4j
 * Browser; Ctrl+Enter (or Cmd+Enter) runs it; the answer goes into the same drawing and table, replacing the drawing
 * or added to it. Analysts do not know Cypher, so the box teaches: starters that explain themselves (picking one puts
 * it in the box, it does not run), a cheat sheet beside the box (open the first time on desktop, closed on phones), every kind and link type with
 * its meaning, errors in plain words with the database's own message under Details, five practice steps, and "Show the
 * query" after a click on the drawing (DrawingBlock fills the box through `fill`). Past queries sit under the bar
 * (this browser only). Read-only, 10 s and 500 rows are the server's (deploy/nornicdb/cypherbox.py). Demo only. */

export type CypherHow = "replace" | "add";

const HISTORY_KEY = "tracelink.cypher.history";
const CHEAT_KEY = "tracelink.cypher.cheatSeen";
const HISTORY_MAX = 20;
const HISTORY_SHOWN = 5;
/** Never drawn (cypherbox.py drops them), so not offered as names either. */
const NOT_OFFERED = new Set(["GraphMeta", "SHARES_AGENT"]);

function readStore(key: string): string | null {
  try { return localStorage.getItem(key); } catch { return null; }
}
function writeStore(key: string, v: string) {
  try { localStorage.setItem(key, v); } catch { /* a private window: kept for this visit only */ }
}
function loadHistory(): string[] {
  try {
    const x = JSON.parse(readStore(HISTORY_KEY) ?? "[]");
    return Array.isArray(x) ? x.filter((q): q is string => typeof q === "string").slice(0, HISTORY_MAX) : [];
  } catch { return []; }
}
const oneLine = (q: string) => q.replace(/\s+/g, " ").trim();

type Status = { t: "idle" } | { t: "busy" } | { t: "ok"; words: string } | { t: "fail"; words: string; detail?: string } | { t: "note"; words: string };

export function GraphCypher({ onAnswer, fill }: {
  onAnswer: (a: CypherAnswer, how: CypherHow, query: string) => string;
  /** "Show the query": text to put in the box (not run); a new `n` puts it in again. */
  fill?: { text: string; words: string; n: number; run?: boolean } | null;
}) {
  const id = useId();
  const [text, setText] = useState("");
  const [how, setHow] = useState<CypherHow>("replace");
  const [st, setSt] = useState<Status>({ t: "idle" });
  const [history, setHistory] = useState<string[]>(loadHistory);
  const [allHistory, setAllHistory] = useState(false);
  const [names, setNames] = useState<{ labels: string[]; types: string[] } | "busy" | "fail" | null>(null);
  // Open the first time on desktop; on phones it starts closed (owner, 1 Dec) so the box comes first.
  const [cheatOpen, setCheatOpen] = useState(() =>
    readStore(CHEAT_KEY) !== "1" && !(typeof matchMedia === "function" && matchMedia(PHONE_MEDIA).matches));
  const [practice, setPractice] = useState(false);
  const box = useRef<HTMLTextAreaElement>(null);
  const ctl = useRef<AbortController | null>(null);
  useEffect(() => () => ctl.current?.abort(), []);
  useEffect(() => { writeStore(CHEAT_KEY, "1"); }, []);   // open the first time only
  useEffect(() => {
    if (!fill) return;
    setText(fill.text);
    // A deep link's starter: run it and leave the focus where the page put it; the cheat sheet folds away so the drawing
    // of the answer is on the first screen (4p). It is one click away.
    if (fill.run) { setCheatOpen(false); run(fill.text); return; }
    setSt({ t: "note", words: fill.words });
    requestAnimationFrame(() => box.current?.focus());
  }, [fill]);   // eslint-disable-line react-hooks/exhaustive-deps

  const put = (q: string, words: string) => {
    setText(q);
    setSt({ t: "note", words });
    requestAnimationFrame(() => { box.current?.focus(); box.current?.setSelectionRange(0, 0); });
  };
  const run = async (q: string, mode: CypherHow = how) => {
    const query = q.trim();
    if (!query) { setSt({ t: "fail", words: "Type a Cypher query first, or pick a starter query." }); box.current?.focus(); return; }
    ctl.current?.abort();
    const c = new AbortController();
    ctl.current = c;
    setSt({ t: "busy" });
    const a = await runCypher(query, c.signal);
    if (c.signal.aborted) return;
    const h = [query, ...history.filter((x) => x !== query)].slice(0, HISTORY_MAX);
    setHistory(h);
    writeStore(HISTORY_KEY, JSON.stringify(h));
    if (!a.ok) { setSt({ t: "fail", words: a.message, detail: a.detail }); return; }
    setSt({ t: "ok", words: onAnswer(a.data, mode, query) });
  };

  const onKey = (ev: KeyboardEvent<HTMLTextAreaElement>) => {
    ev.stopPropagation();   // the drawing's shortcuts (Ctrl+Z, Delete, Ctrl+H) must not act while typing
    if (ev.key === "Enter" && (ev.ctrlKey || ev.metaKey)) { ev.preventDefault(); run(text); }
  };
  const insert = (word: string) => {
    const el = box.current;
    const at = el ? el.selectionStart : text.length;
    const end = el ? el.selectionEnd : text.length;
    setText(text.slice(0, at) + word + text.slice(end));
    requestAnimationFrame(() => { if (el) { el.focus(); el.setSelectionRange(at + word.length, at + word.length); } });
  };
  const loadNames = async () => {
    if (names && names !== "fail") return;
    setNames("busy");
    const [l, t] = await Promise.all([
      // The lists db.labels() / db.relationshipTypes() give, read from the data (those procedures are slow on NornicDB 1.5.2).
      runCypher("MATCH (n) UNWIND labels(n) AS label RETURN DISTINCT label ORDER BY label"),
      runCypher("MATCH ()-[r]->() RETURN DISTINCT type(r) AS type ORDER BY type"),
    ]);
    if (!l.ok || !t.ok) { setNames("fail"); return; }
    const col = (a: CypherAnswer) => a.rows.map((r) => String(r[0])).filter((x) => !NOT_OFFERED.has(x));
    setNames({ labels: col(l.data), types: col(t.data) });
  };
  useEffect(() => { if (cheatOpen) loadNames(); }, [cheatOpen]);   // eslint-disable-line react-hooks/exhaustive-deps

  const busy = st.t === "busy";
  const shownHistory = allHistory ? history : history.slice(0, HISTORY_SHOWN);
  const nameList = (xs: string[], means: Record<string, string>) => (
    <ul className="rel-cypher-names">
      {xs.map((n) => (
        <li key={n}>
          <button type="button" className="rel-cypher-name" onClick={() => insert(`:${n}`)} aria-label={`Put :${n} in the query`}>:{n}</button>
          <span className="rel-cypher-means">{means[n] ?? ""}</span>
        </li>
      ))}
    </ul>
  );
  return (
    <div className="rel-cypher">
      <div className="rel-cypher-main stack-sm">
        <label className="sr-only" htmlFor={`${id}-q`}>Cypher query</label>
        <textarea
          ref={box}
          id={`${id}-q`}
          className="rel-cypher-text"
          rows={Math.min(8, Math.max(3, text.split("\n").length))}
          spellCheck={false}
          autoComplete="off"
          autoCapitalize="off"
          maxLength={4000}
          placeholder={"MATCH path = (p:Person)-[:DIRECTS]->(t:Taxpayer)\nRETURN path LIMIT 50"}
          aria-describedby={`${id}-help`}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={onKey}
        />
        <div className="rel-cypher-bar">
          <button type="button" className="btn primary" onClick={() => run(text)} disabled={busy}>{busy ? "Running…" : "Run"}</button>
          <fieldset className="rel-cypher-how">
            <legend className="sr-only">Put the answer in the drawing by</legend>
            <label><input type="radio" name={`${id}-how`} checked={how === "replace"} onChange={() => setHow("replace")} /> Replace the drawing</label>
            <label><input type="radio" name={`${id}-how`} checked={how === "add"} onChange={() => setHow("add")} /> Add to it</label>
          </fieldset>
          <button type="button" className="btn ghost rel-cypher-link" aria-expanded={practice} onClick={() => setPractice((p) => !p)}>Practice</button>
          <span id={`${id}-help`} className="note-line">Ctrl+Enter runs it. It only reads the demo data, stops after 10 s and shows the first 500 rows.</span>
        </div>
        <div className={`rel-cypher-status${st.t === "fail" ? " is-fail" : ""}`} role="status">
          {st.t === "busy" ? <p>Running the query…</p> : st.t === "idle" ? null : <p>{st.words}</p>}
          {st.t === "fail" && st.detail && (
            <details className="rel-cypher-detail"><summary>Details</summary><p className="mono">{st.detail}</p></details>
          )}
        </div>
        {practice && (
          <section className="rel-panel rel-cypher-practice stack-sm" aria-label="Practice">
            <div className="side-head">
              <h3 className="h-small">Practice: five steps on the demo graph</h3>
              <button type="button" className="btn" onClick={() => setPractice(false)}>Close</button>
            </div>
            <p className="note-line">Each step builds on the one before. Type your own query first; the hint and the answer are there when you need them.</p>
            <ol className="rel-cypher-steps">
              {PRACTICE.map((ex, i) => (
                <li key={ex.task} className="stack-sm">
                  <p className="rel-cypher-task"><strong>{ex.task}</strong></p>
                  <details><summary>Hint</summary><p className="small">{ex.hint}</p></details>
                  <details>
                    <summary>Answer</summary>
                    <pre className="rel-cypher-code">{ex.answer}</pre>
                    <p className="small">Expected: {ex.rows === 1 ? "1 row" : `${ex.rows} rows`}. {ex.result}</p>
                    <button type="button" className="btn" onClick={() => put(ex.answer, `Practice step ${i + 1} is in the box. Press Run or Ctrl+Enter; expect ${ex.rows === 1 ? "1 row" : `${ex.rows} rows`}.`)}>Put the answer in the box</button>
                  </details>
                </li>
              ))}
            </ol>
          </section>
        )}
        <details className="rel-cypher-pop">
          <summary>Starter queries</summary>
          <ul className="rel-cypher-starters">
            {STARTERS.map((s) => (
              <li key={s.title}>
                <button type="button" className="rel-cypher-starter" onClick={() => put(s.query, `“${s.title}” is in the box. Press Run or Ctrl+Enter, or change it first.`)}>
                  <span className="rel-cypher-starter-t">{s.title}</span>
                  <span className="small">{s.finds}</span>
                </button>
                <p className="note-line rel-cypher-try">
                  <strong>Try:</strong> {s.tryHint}{" "}
                  <button type="button" className="btn ghost rel-cypher-link rel-cypher-trybtn" aria-label={`Put the change in the box for “${s.title}”`}
                    onClick={() => put(s.tryQuery, `The changed “${s.title}” is in the box. Press Run or Ctrl+Enter.`)}>Put the change in the box</button>
                </p>
              </li>
            ))}
          </ul>
        </details>
        {history.length > 0 && (
          <details className="rel-cypher-pop rel-cypher-history">
            <summary>Past queries ({history.length})</summary>
            <ol>
              {shownHistory.map((q) => (
                <li key={q}>
                  <button type="button" className="rel-cypher-past" disabled={busy} title={q} onClick={() => { setText(q); run(q); }}>
                    <span className="sr-only">Run again: </span>{oneLine(q)}
                  </button>
                </li>
              ))}
            </ol>
            {history.length > HISTORY_SHOWN && (
              <button type="button" className="btn ghost rel-cypher-link" onClick={() => setAllHistory((x) => !x)}>
                {allHistory ? "Show fewer" : `Show all ${history.length}`}
              </button>
            )}
          </details>
        )}
      </div>
      <details className="rel-cypher-side" open={cheatOpen} onToggle={(e) => setCheatOpen((e.currentTarget as HTMLDetailsElement).open)}>
        <summary>Cheat sheet</summary>
        <dl className="rel-cypher-cheat">
          {CHEAT.map((c) => (
            <div key={c.code}>
              <dt><code>{c.code}</code></dt>
              <dd>{c.means}<br /><code className="rel-cypher-eg">{c.example}</code></dd>
            </div>
          ))}
        </dl>
        <h3 className="h-small">Kinds and link types</h3>
        <p className="note-line">Click a name to put it in the query where the cursor is.</p>
        {names === "busy" || names === null ? <p className="note-line">Reading the names…</p>
          : names === "fail" ? <p className="note-line">The names did not load. <button type="button" className="btn ghost rel-cypher-link" onClick={loadNames}>Try again</button></p>
          : (
            <>
              <h4 className="rel-cypher-sub">Kinds of dot</h4>
              {nameList(names.labels, KIND_MEANS)}
              <h4 className="rel-cypher-sub">Link types</h4>
              {nameList(names.types, TYPE_MEANS)}
            </>
          )}
      </details>
    </div>
  );
}

/** A Cypher answer's table: its own columns, numbers right-aligned with digit grouping, lists joined. */
export function CypherTable({ a }: { a: CypherAnswer }) {
  const cell = (v: unknown): string => {
    if (v === null || v === undefined) return "";
    if (typeof v === "number") return v.toLocaleString("en-GB", { maximumFractionDigits: 2 });
    if (Array.isArray(v)) return v.map(cell).join(", ");
    if (typeof v === "object") return JSON.stringify(v);
    return String(v);
  };
  return (
    <div className="table-wrap rel-cypher-table">
      <table>
        <caption>Query result: {a.shown === 1 ? "1 row" : `${a.shown} rows`}{a.more ? ` (the first ${a.cap})` : ""}</caption>
        <thead><tr>{a.columns.map((c) => <th key={c} scope="col">{c}</th>)}</tr></thead>
        <tbody>
          {a.rows.map((r, i) => (
            <tr key={i}>{r.map((v, j) => <td key={j} className={typeof v === "number" ? "num" : undefined}>{cell(v)}</td>)}</tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
