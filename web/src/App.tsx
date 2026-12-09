import { STARTERS } from "./cypherTeach";
import { RoleSwitch } from "./roleSwitch";
import { isStaticSite } from "./relate/client";
import { useEffect, useState } from "react";
import { loadGraphHealth, loadMeta, NoData, type GraphHealth, type Meta } from "./data";
import { Worklist } from "./pages/Worklist";
import { CasePage } from "./pages/CasePage";
import { Footer } from "./footer";
import { GraphExplorer } from "./pages/Relationships";
import { CASE_KEY, caseQ } from "./caseKey";

export type Route = { page: "worklist" | "case" | "graph"; arg?: string; query: URLSearchParams };

/** Where an old link goes now that the Checks and About pages are gone (sh1): #/checks/R4 lists R4's cases on the
 * worklist, #/checks and #/about open the worklist. null = the hash is current. */
export function oldHashTarget(hash: string): string | null {
  const [path] = hash.replace(/^#\/?/, "").split("?");
  const [page, arg] = path.split("/");
  if (page === "checks") return /^R[1-9]$/.test(arg ?? "") ? `#/?check=${arg}` : "#/";
  if (page === "about") return "#/";
  return null;
}

function parse(): Route {
  const old = oldHashTarget(window.location.hash);
  if (old) window.history.replaceState(null, "", old);
  const h = window.location.hash.replace(/^#\/?/, "");
  const [path, qs] = h.split("?");
  const [page, arg] = path.split("/");
  const query = new URLSearchParams(qs || "");
  if (page === "case" && arg) return { page: "case", arg, query };
  if (page === "graph") return { page, arg, query };
  return { page: "worklist", query };
}

const NAV: [Route["page"], string, string][] = [
  ["worklist", "#/", "Worklist"],
  ["graph", "#/graph", "Graph"],
];

const TITLES: Record<Route["page"], string> = {
  worklist: "Worklist",
  case: "Case",
  graph: "Graph",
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
    const t = route.page === "case" && route.arg ? `${route.arg.split("+").join(" + ")} · Tracelink` : `${TITLES[route.page]} · Tracelink`;
    document.title = t;
    if (!route.arg || route.page === "case") window.scrollTo(0, 0);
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
          <RoleSwitch />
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
          <CasePage refId={route.arg!} meta={meta} query={route.query} />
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
        ) : (
          <Worklist meta={meta} query={route.query} />
        )}
      </main>
      <Footer />
    </>
  );
}


/** A quiet status line split into two parts: the office store (records, checks, source) and Relate (case files). */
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
  const cf = h?.caseFiles;
  const officeSrc = o && o.engine !== "demo file" ? o.engine : "demo file";
  const officeTitle = o?.note ?? (o?.version
    ? `The office graph server (${o.version}) ran the nine checks for the worklist in ${n(o.checksMs ?? 0)} ms`
    : "The demo file stands in for an office graph server; records and checks come from it");
  const cfTotal = cf?.total ?? (b ? 0 : undefined);
  const cfSealed = cf?.sealed ?? 0;
  const relateTitle = "Each case is pulled out of the office\u2019s records into its own Relate file.";
  return (
    <p className="relate-line" role={b ? "status" : undefined}>
      <span className="relate-dot" aria-hidden="true" />
      <span className="office-store" title={officeTitle}>
        Office records: {n(r.nodes)} · {n(r.relationships)} links · {n(r.checks)} checks in {n(r.checksMs)}{"\u00a0"}ms ({officeSrc})
        {b && !b.same ? " · findings differ from the worklist" : null}
        {!b && o && o.engine !== "demo file" && o.same === false ? " · findings differ" : null}
      </span>
      {cfTotal !== undefined ? (
        <span className="relate-cases" title={relateTitle}>
          <span className="relate-name">Relate</span>{b ? " in your browser" : ""}: {n(cfTotal)} case {cfTotal === 1 ? "file" : "files"}{cfSealed > 0 ? ` (${n(cfSealed)} sealed)` : ""}
        </span>
      ) : null}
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
