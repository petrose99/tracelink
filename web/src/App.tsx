import { STARTERS } from "./cypherTeach";
import { isStaticSite } from "./relate/client";
import { useEffect, useState } from "react";
import { loadGraphHealth, loadMeta, NoData, type GraphHealth, type Meta } from "./data";
import { Worklist } from "./pages/Worklist";
import { CasePage } from "./pages/CasePage";
import { ChecksPage } from "./pages/ChecksPage";
import { AboutPage } from "./pages/AboutPage";
import { GraphExplorer } from "./pages/Relationships";
import { CASE_KEY, caseQ } from "./caseKey";

export type Route = { page: "worklist" | "case" | "checks" | "graph" | "about"; arg?: string; query: URLSearchParams };

function parse(): Route {
  const h = window.location.hash.replace(/^#\/?/, "");
  const [path, qs] = h.split("?");
  const [page, arg] = path.split("/");
  const query = new URLSearchParams(qs || "");
  if (page === "case" && arg) return { page: "case", arg, query };
  if (page === "checks" || page === "about" || page === "graph") return { page, arg, query };
  return { page: "worklist", query };
}

const NAV: [Route["page"], string, string][] = [
  ["worklist", "#/", "Worklist"],
  ["checks", "#/checks", "Checks"],
  ["graph", "#/graph", "Graph"],
  ["about", "#/about", "About"],
];

const TITLES: Record<Route["page"], string> = {
  worklist: "Worklist",
  case: "Case",
  checks: "Checks",
  graph: "Graph",
  about: "About",
};

export function App() {
  const [route, setRoute] = useState<Route>(parse);
  const [meta, setMeta] = useState<Meta | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [noData, setNoData] = useState(false);
  useEffect(() => {
    const on = () => {
      setRoute(parse());
    };
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);

  useEffect(() => {
    loadMeta().then(setMeta, (e) => (e instanceof NoData ? setNoData(true) : setError(String(e))));
  }, []);

  useEffect(() => {
    const t = route.page === "case" && route.arg ? `${route.arg} · Tracelink` : `${TITLES[route.page]} · Tracelink`;
    document.title = t;
    if (!route.arg || route.page === "case") window.scrollTo(0, 0);
    const target = route.arg && route.page === "checks" ? document.getElementById(route.arg) : null;
    if (target) target.scrollIntoView();
  }, [route.page, route.arg, meta]);

  const active = route.page === "case" ? "worklist" : route.page;
  return (
    <>
      <a className="skip" href="#main" onClick={(e) => { e.preventDefault(); document.getElementById("main")?.focus(); }}>
        Skip to content
      </a>
      <aside className="demo-banner" aria-label="Data notice">
        <strong>Made-up data: Norvale is not a real country, and no firm here is real</strong>
      </aside>
      <div className="shell-rule" />
      <header className="top">
        <div className="top-inner">
          <a className="brand" href="#/">
            <svg className="brand-mark" viewBox="0 0 26 26" aria-hidden="true" focusable="false">
              <circle cx="13" cy="13" r="13" fill="#f05a28" />
              <path d="M7.5 8h11M13 8v11" stroke="#fff" strokeWidth="2.6" fill="none" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
            <span>
              <span className="brand-name">Tracelink</span>
              <span className="brand-sub">A worklist for tax officers: links between firms that returns do not declare, from records you already hold</span>
            </span>
          </a>
          <RelateLine />
          <nav className="nav" aria-label="Main">
            {NAV.map(([p, href, label]) => (
              <a key={p} href={href} aria-current={active === p ? "page" : undefined}>
                {label}
              </a>
            ))}
          </nav>
        </div>
      </header>
      <main id="main" tabIndex={-1}>
        {noData ? (
          <div className="card stack-sm">
            <h1>No data is loaded</h1>
            <p className="lede">
              The page reads its data from the Tracelink server. Start it from the repository root with <code>python server.py</code> and open the address it prints.
            </p>
          </div>
        ) : error ? (
          <div className="card" role="alert">
            <h1>The data could not be loaded</h1>
            <p className="lede">The app reads its data from the data/ folder next to the page. {error}</p>
          </div>
        ) : !meta ? (
          <p className="muted" role="status">Loading…</p>
        ) : route.page === "case" ? (
          <CasePage refId={route.arg!} meta={meta} />
        ) : route.page === "checks" ? (
          <ChecksPage meta={meta} />
        ) : route.page === "graph" ? (
          <section className="stack" aria-labelledby="graph-page-h">
            <div className="stack-sm">
              <h1 id="graph-page-h">Graph</h1>
              <p className="lede">
                Ask the office store yourself: search for a firm, person or record, or type Cypher. Pick a dot to see it;
                double-click to open its links. {isStaticSite ? "Relate runs in your browser on a copy; nothing shared can change." : "Read-only: nothing here can change the store."}
              </p>
            </div>
            <GraphExplorer seed={CASE_KEY.test(caseQ(route.query, "from")) ? caseQ(route.query, "from")
              : CASE_KEY.test(caseQ(route.query, "case")) ? caseQ(route.query, "case")
              : route.query.get("q") || route.query.get("case") ? "NV-T-047" : null}
              finding={CASE_KEY.test(caseQ(route.query, "case")) && /^R[1-9]$/.test(route.query.get("check") ?? "")
                ? { caseRef: caseQ(route.query, "case"), check: route.query.get("check")! } : null}
              starter={route.query.get("q") ? starterOf(route.query.get("q")) : null} />
          </section>
        ) : route.page === "about" ? (
          <AboutPage />
        ) : (
          <Worklist meta={meta} query={route.query} />
        )}
      </main>
      <footer>
        <div>
          Tracelink runs on Relate, on Norvale, a made-up country: every firm, person and amount (XTS) is invented. A check raises a question; an officer decides.
        </div>
      </footer>
    </>
  );
}


/** A quiet status line: the graph engine and the store's real size, from /api/health. Nothing shows if health does not answer. */
function RelateLine() {
  const [h, setH] = useState<GraphHealth | null>(null);
  const [waiting, setWaiting] = useState(isStaticSite);
  useEffect(() => {
    loadGraphHealth().then((a) => setH(a.state === "ok" ? a.data : null), () => setH(null)).finally(() => setWaiting(false));
  }, []);
  const r = h?.relate;
  if (!r) {
    return waiting
      ? <p className="relate-line" role="status"><span className="relate-dot" aria-hidden="true" />Loading Relate in your browser…</p>
      : null;
  }
  const n = (x: number) => x.toLocaleString("en-GB");
  const b = h?.browser;
  const o = h?.office;
  return (
    <p className="relate-line" role={b ? "status" : undefined}>
      <span className="relate-dot" aria-hidden="true" />
      <span>
        <span className="relate-name">Relate</span>{b ? " in your browser" : ""} · {n(r.nodes)} nodes · {n(r.relationships)} links · {n(r.checks)} checks in {n(r.checksMs)}{"\u00a0"}ms
        {b && !b.same ? " · its results differ from the worklist's" : null}
      </span>
      <span className="office-store" title={o?.note ?? (o?.version ? `The office graph server (${o.version}) ran the nine checks for the worklist in ${n(o.checksMs ?? 0)} ms` : "No office graph server is running; the demo file built the worklist")}>
        Office store: {o && o.engine !== "demo file" ? o.engine : "demo file"}
        {o && o.engine !== "demo file" && o.same === false ? " · its findings differ from Relate's" : null}
      </span>
    </p>
  );
}

/** #/graph?q=<n> runs starter n (1-based) or the starter whose title starts with the words given. A bare #/graph runs
 * none: it opens on the worklist's top case, two steps out (4u). */
function starterOf(q: string | null): number {
  if (!q) return 1;
  const n = Number(q);
  if (Number.isInteger(n) && n >= 1 && n <= STARTERS.length) return n;
  const w = q.toLowerCase().replace(/[-_+]/g, " ").trim();
  const i = STARTERS.findIndex((s) => s.title.toLowerCase().startsWith(w));
  return i >= 0 ? i + 1 : 1;
}
