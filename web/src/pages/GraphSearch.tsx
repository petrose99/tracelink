import { useEffect, useId, useRef, useState, type FocusEvent, type KeyboardEvent } from "react";
import { searchGraph, type GNode, type GraphMode, type GSearch } from "../data";
import { kindWord } from "../relLayout";
import { kindOfLabel } from "../graphSource";

/* The search bar over the drawing (Neo4j Bloom's search bar, research 85; contract docs/wayfinder-reports/147/graph-api-neo4j.md
 * `GET /api/graph/search`). A combobox: typing waits 250 ms, a newer keystroke cancels the older request, suggestions
 * show in a list, and choosing one adds the node to the drawing and selects it. "Nothing found" is said in words, and
 * so is a capped answer. No reason field (owner decision, 1 Dec). */

type State = { t: "idle" } | { t: "busy" } | { t: "ok"; r: GSearch } | { t: "fail"; why: string };

const WAIT_MS = 250;

/** "VatReturn" → "Vat return"; a kind the drawing knows gets its everyday word ("Taxpayer" → "Firm"). */
function kindText(label: string): string {
  const k = kindOfLabel(label);
  if (k !== "party") return kindWord(k);
  const w = label.replace(/([a-z])([A-Z])/g, "$1 $2").toLowerCase();
  return w.charAt(0).toUpperCase() + w.slice(1);
}

export function GraphSearch({ onPick }: { mode?: GraphMode; onPick: (g: GNode) => void }) {
  const [q, setQ] = useState("");
  const [st, setSt] = useState<State>({ t: "idle" });
  const [open, setOpen] = useState(false);
  const [act, setAct] = useState(-1);
  const [accepts, setAccepts] = useState<string | null>(null);
  const id = useId();
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const text = q.trim();
    if (text.length < 2) { setSt({ t: "idle" }); setAct(-1); return; }
    const ctl = new AbortController();
    const timer = setTimeout(async () => {
      setSt({ t: "busy" });
      const a = await searchGraph(text.slice(0, 80), ctl.signal);
      if (ctl.signal.aborted) return;   // a newer keystroke already asked again
      if (a.state === "ok") {
        setSt({ t: "ok", r: a.data });
        setAct(a.data.results.length ? 0 : -1);
        if (a.data.accepts) setAccepts(a.data.accepts);
      } else {
        setSt({ t: "fail", why: a.state === "error" ? `the search did not work (${a.message})` : "search needs the graph, which is not answering" });
      }
    }, WAIT_MS);
    return () => { clearTimeout(timer); ctl.abort(); };
  }, [q]);

  const results = st.t === "ok" ? st.r.results : [];
  const choose = (g: GNode) => { onPick(g); setOpen(false); setQ(""); };
  const onKey = (ev: KeyboardEvent<HTMLInputElement>) => {
    ev.stopPropagation();   // the drawing's shortcuts (Ctrl+Z, Delete) must not act while typing
    if (ev.key === "ArrowDown" && results.length) { setOpen(true); setAct((i) => (i + 1) % results.length); ev.preventDefault(); }
    else if (ev.key === "ArrowUp" && results.length) { setOpen(true); setAct((i) => (i <= 0 ? results.length - 1 : i - 1)); ev.preventDefault(); }
    else if (ev.key === "Enter" && open && act >= 0 && results[act]) { choose(results[act]); ev.preventDefault(); }
    else if (ev.key === "Escape") { if (open && q) setOpen(false); else setQ(""); ev.preventDefault(); }
  };
  const onBlur = (ev: FocusEvent<HTMLDivElement>) => {
    if (!ev.currentTarget.contains(ev.relatedTarget as Node | null)) setOpen(false);
  };

  const shownText = q.trim();
  let words = "";
  if (shownText.length === 1) words = "Type at least 2 characters.";
  else if (st.t === "busy") words = "Searching…";
  else if (st.t === "fail") words = `Nothing to show: ${st.why}.`;
  else if (st.t === "ok" && !st.r.results.length) words = `Nothing found for “${st.r.q}”.${accepts ? ` It looks for: ${accepts}.` : ""}`;
  else if (st.t === "ok" && (st.r.capped || st.r.total > st.r.shown)) words = `Showing ${st.r.shown} of ${st.r.total}${st.r.capped ? "+" : ""}: type more to narrow.`;
  else if (st.t === "ok") words = st.r.shown === 1 ? "1 match." : `${st.r.shown} matches.`;
  const expanded = open && shownText.length > 0;
  // sh1 §4.6: the placeholder says the search forgives a misspelling (the full-text index), with one to try.
  // On a phone the drawing's search box is too narrow for it, so the example keeps its place in a shorter line.
  const hint = window.matchMedia("(max-width: 760px)").matches
    ? "Name, id or misspelling: Elm Minrals"
    : "A firm, person or record, or a misspelling: Elm Minrals";

  return (
    <div className="rel-search" onBlur={onBlur}>
      <label className="sr-only" htmlFor={`${id}-q`}>Search the graph</label>
      <input
        ref={input}
        id={`${id}-q`}
        type="search"
        role="combobox"
        autoComplete="off"
        spellCheck={false}
        maxLength={80}
        placeholder={hint}
        title={accepts ? undefined : "A firm, person, account or record id, or a name as any record writes it"}
        aria-expanded={expanded && results.length > 0}
        aria-controls={`${id}-list`}
        aria-autocomplete="list"
        aria-activedescendant={expanded && act >= 0 && results[act] ? `${id}-o${act}` : undefined}
        aria-describedby={`${id}-words`}
        value={q}
        onChange={(e) => { setQ(e.target.value); setOpen(true); }}
        onFocus={() => setOpen(true)}
        onKeyDown={onKey}
      />
      <div className="rel-search-pop" hidden={!expanded}>
        <ul id={`${id}-list`} role="listbox" aria-label="Matches" className="rel-search-list">
          {results.map((g, i) => (
            <li
              key={g.id}
              id={`${id}-o${i}`}
              role="option"
              aria-selected={i === act}
              onMouseDown={(e) => e.preventDefault()}
              onMouseEnter={() => setAct(i)}
              onClick={() => choose(g)}
            >
              <span className="rel-search-name">{g.caption || g.id}</span>
              <span className="note-line">{kindText(g.kind)}{g.caption !== g.id ? <> · <span className="mono">{g.id}</span></> : null}</span>
              {g.foundAs && (
                <span className="note-line rel-search-spelt">
                  Written “{g.foundAs.text}” on {g.foundAs.count > 1 ? `${g.foundAs.count} ${g.foundAs.where.replace("entry", "entries").replace("account", "accounts")}` : `${g.foundAs.where} ${g.foundAs.records[0]}`}: {g.foundAs.why}
                </span>
              )}
              {!g.foundAs && g.matched === "spelling" && <span className="note-line rel-search-spelt">Close to what you typed</span>}
              {g.sameName?.map((x) => <span key={x.other} className="note-line rel-search-spelt">{x.why}</span>)}
            </li>
          ))}
        </ul>
        {words && <p className="note-line rel-search-words" aria-hidden="true">{words}</p>}
      </div>
      <span id={`${id}-words`} className="sr-only" role="status">{expanded ? words : ""}</span>
    </div>
  );
}
