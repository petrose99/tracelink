/**
 * The route panel (step 4zy; path-journey-ux.md): how a dot is linked to the case firm, as numbered steps an officer
 * would say aloud, each with its records and who wrote them, and a closing "Why it matters" built from the case's
 * findings (never the agent). It takes the drawing's side column while a route is open; the drawing fades the rest
 * to 25% and puts the step number on the route's lines. The officer steps (Previous/Next, [ and ]); nothing plays.
 */
import { useState } from "react";
import { Arrows, jumpToCard } from "../components";
import type { CaseRoutes, Route, RouteStep } from "../data";
import { CHAIN_CHECKS, hasPayments, type MoneyWay, type RouteView } from "../routeMoney";

export type RouteAsk = { from: string; to?: string; fromName: string; toName: string; two: boolean };

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;
const PAY_DAY = (iso: string | null) => {
  if (!iso) return "";
  const [y, m, d] = iso.slice(0, 10).split("-");
  return `${Number(d)} ${["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][Number(m) - 1]} ${y}`;
};
const AMOUNT = (x: number) => x.toLocaleString("en-GB", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

/** What the panel says when Relate gives no route to show (path-journey-ux.md 3.8). */
export function noRouteWords(ask: RouteAsk, r: CaseRoutes | null, timeout: boolean): string {
  if (timeout) return "Relate did not answer within 5 seconds, so no route is shown. The drawing has not changed.";
  if (!r) return "";
  if (r.state === "hub" && r.hub) return `${r.hub.why}, so routes are not traced from it.`;
  if (r.state === "hubs" && r.hubs.length) return `The only routes go through ${r.hubs[0].why}, so no route is shown.`;
  return `Relate found no chain of records of ${r.maxLinks ?? 4} links or fewer between ${ask.fromName} and ${ask.toName}. `
    + "They may still be linked through more links, or through records Tracelink does not hold (contracts, loan agreements).";
}

function Sources({ s }: { s: RouteStep }) {
  const [open, setOpen] = useState<number | null>(null);
  return (
    <div className="route-sources">
      {s.sources.map((src, i) => (
        <div key={i}>
          <button type="button" className="linkish route-src" aria-expanded={open === i} disabled={!src.ids.length}
            onClick={(ev) => { ev.stopPropagation(); setOpen(open === i ? null : i); }}>
            {src.label}{src.ids.length ? " ›" : ""}
          </button>
          {src.who && <span className="muted"> · {src.who}</span>}
          {open === i && (
            <ul className="plain mono-list route-ids">{src.ids.map((id) => <li key={id} className="mono">{id}</li>)}</ul>
          )}
        </div>
      ))}
    </div>
  );
}

function Payments({ s, lit, onPay }: { s: RouteStep; lit: string | null; onPay: (id: string | null) => void }) {
  if (!s.payments || s.payments.length < 2) return null;
  return (
    <details className="route-pays" open onClick={(ev) => ev.stopPropagation()}>
      <summary>The {s.payments.length} payments, in date order</summary>
      <ul className="plain small">
        {s.payments.map((p) => (
          <li key={p.id}>
            <button type="button" className="route-pay" aria-pressed={lit === p.id} title="Light this payment on the drawing"
              onClick={() => onPay(lit === p.id ? null : p.id)}>
              <span className="route-pay-day">{PAY_DAY(p.date)}</span> <span className="route-pay-amt">{AMOUNT(p.amount)}</span>
              <span className="route-pay-who">{p.fromName} → {p.toName}</span>
            </button>
          </li>
        ))}
      </ul>
      {s.totals && <p className="small">{s.totals.map((t) => `${t.fromName} paid ${t.toName} ${AMOUNT(t.amount)} XTS`).join("; ")}.</p>}
    </details>
  );
}

/** "2 more routes of the same length: through …" (i2-borrow-ux.md 3.3): each name swaps in for the last route shown. */
function Ties({ res, view, onView }: { res: CaseRoutes; view: RouteView; onView: (v: RouteView) => void }) {
  const ties = res.ties ?? [];
  if (!ties.length || !res.routes.length) return null;
  const last = res.routes[res.routes.length - 1];
  const offer: { name: string; tie: number | null }[] = [
    ...(view.tie != null ? [{ name: last.name, tie: null }] : []),
    ...ties.map((t, i) => ({ name: t.name, tie: i })).filter((x) => x.tie !== view.tie),
  ];
  const lower = (x: string) => x.charAt(0).toLowerCase() + x.slice(1);
  return (
    <p className="small muted route-ties">
      {plural(offer.length, "more route", "more routes")} of the same length:{" "}
      {offer.map((o, i) => (
        <span key={o.name}>{i ? ", " : ""}<button type="button" className="linkish" title={`Show it in place of ${view.tie != null ? res.ties![view.tie].name : last.name}`}
          onClick={() => onView({ ...view, tie: o.tie })}>{lower(o.name)}</button></span>
      ))}.
    </p>
  );
}

const firstWord = (name: string) => name.split(/\s+/)[0] ?? name;

/** Follow the money (i2's direction and sequential events): one row, only when a route has a payment step. */
function FollowMoney({ ask, res, view, onView }: { ask: RouteAsk; res: CaseRoutes; view: RouteView; onView: (v: RouteView) => void }) {
  if (![...res.routes, ...(res.ties ?? [])].some(hasPayments)) return null;
  // The date-order box: only on a case where money moved in a chain (R6, R7), and only when a route has two payment
  // steps for it to order (with routes of at most 4 links, a route has one payment step at most).
  const chain = (res.checks ?? []).some((c) => CHAIN_CHECKS.includes(c))
    && [...res.routes, ...(res.ties ?? [])].some((r) => r.steps.filter((s) => s.kind === "payments").length > 1);
  // Short labels so the three sit on one line (fx1); each button's name and the line under it say which way in full.
  const ways: [MoneyWay, string, string][] = [["either", "Either way", "Money either way"],
    ["toCase", ask.two ? `To ${firstWord(ask.toName)}` : "Paid in", `${ask.fromName} to ${ask.toName}`],
    ["fromCase", ask.two ? `To ${firstWord(ask.fromName)}` : "Paid out", `${ask.toName} to ${ask.fromName}`]];
  const on = ways.find(([w]) => w === view.way);
  return (
    <div className="route-money stack-sm">
      <span className="small" id="route-money-h">Follow the money</span>
      <div className="seg route-filter" role="group" aria-labelledby="route-money-h">
        {ways.map(([w, label, full]) => <button key={w} type="button" aria-pressed={view.way === w} title={full}
          aria-label={w === "either" ? undefined : `${label}: ${full}`} onClick={() => onView({ ...view, way: w })}>{label}</button>)}
      </div>
      {on && on[0] !== "either" && <p className="small muted route-filter-says">Only money from {on[2]}.</p>}
      {chain && (
        <label className="small route-order">
          <input type="checkbox" checked={view.inOrder} onChange={(e) => onView({ ...view, inOrder: e.target.checked })} />{" "}
          Each payment on or after the one before
        </label>
      )}
    </div>
  );
}

/** What the panel says when Follow the money leaves no route. */
export function noMoneyWords(ask: RouteAsk, v: RouteView): string {
  const order = "each payment on or after the one before";
  if (v.way === "either") return `No route has ${order}. Clear the date-order box to see all routes.`;
  const [f, t] = v.way === "toCase" ? [ask.fromName, ask.toName] : [ask.toName, ask.fromName];
  return `No route has money moving from ${f} to ${t}${v.inOrder ? ` with ${order}` : ""}. Set Follow the money to Either way to see all routes.`;
}

function WhyItMatters({ r }: { r: Route }) {
  return (
    <section className="route-why stack-sm" aria-labelledby="route-why-h">
      <h4 id="route-why-h" className="heading-sans">Why it matters</h4>
      {r.closing.findings.map((f) => (
        <div key={f.check} className="stack-sm">
          <p className="small"><Arrows text={f.why} />.</p>
          <p className="small"><a className="badge outline" href={window.location.hash.split("?")[0] || "#/"} onClick={(e) => jumpToCard(e, f.check)}>{f.check} · {f.name}</a></p>
          {f.ask && <p className="small"><strong>Ask:</strong> {f.ask}</p>}
          {f.lawful.length > 0 && (
            <div className="small">
              <strong>Could be lawful if:</strong>
              <ul className="route-lawful">{f.lawful.map((x) => <li key={x}>{x}</li>)}</ul>
            </div>
          )}
        </div>
      ))}
      {r.closing.lines.map((x) => <p key={x} className="small">{x}</p>)}
    </section>
  );
}

export function RouteJourney({ ask, res, list, view, onView, busy, loading, timeout, pick, onPick, cur, onStep, onClose, onRetry, added, onUndo, uses, lit, onPay }: {
  ask: RouteAsk; res: CaseRoutes | null; busy: boolean; timeout: boolean;
  /** The routes on offer: Relate's, with a tie swapped in and Follow the money applied (routeMoney.ts). */
  list: Route[]; view: RouteView; onView: (v: RouteView) => void;
  /** The static site's Relate is still loading in the browser. */
  loading: boolean;
  pick: number; onPick: (i: number) => void; cur: number; onStep: (i: number) => void;
  onClose: () => void; onRetry: () => void;
  /** Dots this route added to the drawing (Undo takes them out again). */
  added: number; onUndo: () => void;
  /** Link kinds the route uses that are switched off or hidden in the drawing ("They show while the route is open"). */
  uses: string[];
  /** The payment lit on the drawing, if any. */
  lit: string | null; onPay: (id: string | null) => void;
}) {
  const title = ask.two ? `How ${ask.fromName} and ${ask.toName} are linked` : `How ${ask.fromName} is linked to ${ask.toName} (this case)`;
  const r = list[pick] ?? null;
  const steps = r?.steps ?? [];
  const live = r && steps[cur] ? `Step ${cur + 1} of ${steps.length}. ${steps[cur].text}` : "";
  const filtered = !!res && res.routes.length > 0 && !list.length;
  return (
    <section className="route-panel stack-sm" aria-labelledby="route-h">
      <h3 id="route-h" className="route-title">{title}</h3>
      {busy && (
        <div className="stack-sm" role="status">
          <p className="small">{loading
            ? "The graph is still loading in your browser. Routes can be asked once the header reads \u201cRelate in your browser\u201d."
            : "Asking Relate…"}</p>
          <div className="route-skel" aria-hidden="true" /><div className="route-skel" aria-hidden="true" />
        </div>
      )}
      {!busy && !res?.routes.length && (
        <div className="stack-sm">
          <p className="small" role="status">{noRouteWords(ask, res, timeout)}</p>
          {timeout && <p><button type="button" className="btn" onClick={onRetry}>Try again</button></p>}
        </div>
      )}
      {!busy && res && res.routes.length > 0 && (
        <>
          {list.length > 1 && (
            <div className="route-pick stack-sm">
              <span className="small" id="route-pick-h">{list.length} routes: pick one</span>
              <div className="seg route-switch" role="group" aria-labelledby="route-pick-h">
                {list.map((x, i) => <button key={x.name} type="button" aria-pressed={i === pick} onClick={() => onPick(i)}>{x.name}</button>)}
              </div>
            </div>
          )}
          <Ties res={res} view={view} onView={onView} />
          {res.hubs.map((h) => (
            <p key={h.id} className="small muted">{plural(h.routes, "more route goes", "more routes go")} through {h.why}, so {h.routes === 1 ? "that route is" : "those routes are"} not shown.</p>
          ))}
          <FollowMoney ask={ask} res={res} view={view} onView={onView} />
          {filtered && <p className="small" role="status">{noMoneyWords(ask, view)}</p>}
          {r && added > 0 && (
            <p className="small">{plural(added, "dot", "dots")} added to show this route. <button type="button" className="linkish" onClick={onUndo}>Undo</button></p>
          )}
          {r && uses.length > 0 && <p className="small muted">This route uses {uses.join(" and ")}, which {uses.length === 1 ? "is" : "are"} switched off or hidden in the drawing. They show while the route is open.</p>}
          {r && (
            <>
              <div className="route-stepper">
                <span className="small">Step {cur + 1} of {steps.length}</span>
                <button type="button" className="btn" disabled={cur === 0} onClick={() => onStep(cur - 1)}>‹ Previous</button>
                <button type="button" className="btn" disabled={cur >= steps.length - 1} onClick={() => onStep(cur + 1)}>Next ›</button>
              </div>
              <ol className="route-steps">
                {steps.map((s, i) => (
                  <li key={i} className={i === cur ? "route-step current" : "route-step"} aria-current={i === cur ? "step" : undefined}
                    onClick={() => onStep(i)}>
                    <span className="route-num" aria-hidden="true">{s.n}</span>
                    <div className="stack-sm">
                      <button type="button" className="route-text" onClick={(ev) => { ev.stopPropagation(); onStep(i); }}>{s.text}</button>
                      <Sources s={s} />
                      <Payments s={s} lit={lit} onPay={(id) => { if (i !== cur) onStep(i); onPay(id); }} />
                    </div>
                  </li>
                ))}
              </ol>
              <WhyItMatters r={r} />
            </>
          )}
          <p className="sr-only" aria-live="polite">{live}</p>
        </>
      )}
      <p><button type="button" className="btn" onClick={onClose}>Close the route</button></p>
    </section>
  );
}
