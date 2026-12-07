/**
 * The route panel (step 4zy; path-journey-ux.md): how a dot is linked to the case firm, as numbered steps an officer
 * would say aloud, each with its records and who wrote them, and a closing "Why it matters" built from the case's
 * findings (never the agent). It takes the drawing's side column while a route is open; the drawing fades the rest
 * to 25% and puts the step number on the route's lines. The officer steps (Previous/Next, [ and ]); nothing plays.
 */
import { useState } from "react";
import type { CaseRoutes, Route, RouteStep } from "../data";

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

function Payments({ s }: { s: RouteStep }) {
  if (!s.payments || s.payments.length < 2) return null;
  return (
    <details className="route-pays" open onClick={(ev) => ev.stopPropagation()}>
      <summary>The {s.payments.length} payments, in date order</summary>
      <ul className="plain small">
        {s.payments.map((p) => (
          <li key={p.id}><span className="route-pay-day">{PAY_DAY(p.date)}</span> <span>{p.fromName} → {p.toName}</span> <span className="route-pay-amt">{AMOUNT(p.amount)}</span></li>
        ))}
      </ul>
      {s.totals && <p className="small">{s.totals.map((t) => `${t.fromName} paid ${AMOUNT(t.amount)} XTS`).join("; ")}.</p>}
    </details>
  );
}

function WhyItMatters({ r }: { r: Route }) {
  return (
    <section className="route-why stack-sm" aria-labelledby="route-why-h">
      <h4 id="route-why-h" className="heading-sans">Why it matters</h4>
      {r.closing.findings.map((f) => (
        <div key={f.check} className="stack-sm">
          <p className="small">{f.why}.</p>
          <p className="small"><a className="badge outline" href={`#/checks/${f.check}`}>{f.check} · {f.name}</a></p>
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

export function RouteJourney({ ask, res, busy, timeout, pick, onPick, cur, onStep, onClose, onRetry, added, onUndo, uses }: {
  ask: RouteAsk; res: CaseRoutes | null; busy: boolean; timeout: boolean;
  pick: number; onPick: (i: number) => void; cur: number; onStep: (i: number) => void;
  onClose: () => void; onRetry: () => void;
  /** Dots this route added to the drawing (Undo takes them out again). */
  added: number; onUndo: () => void;
  /** Link kinds the route uses that are switched off or hidden in the drawing ("They show while the route is open"). */
  uses: string[];
}) {
  const title = ask.two ? `How ${ask.fromName} and ${ask.toName} are linked` : `How ${ask.fromName} is linked to ${ask.toName} (this case)`;
  const r = res?.routes[pick] ?? null;
  const steps = r?.steps ?? [];
  const live = r && steps[cur] ? `Step ${cur + 1} of ${steps.length}. ${steps[cur].text}` : "";
  return (
    <section className="route-panel stack-sm" aria-labelledby="route-h">
      <h3 id="route-h" className="route-title">{title}</h3>
      {busy && (
        <div className="stack-sm" role="status">
          <p className="small">Asking Relate…</p>
          <div className="route-skel" aria-hidden="true" /><div className="route-skel" aria-hidden="true" />
        </div>
      )}
      {!busy && !r && (
        <div className="stack-sm">
          <p className="small" role="status">{noRouteWords(ask, res, timeout)}</p>
          {timeout && <p><button type="button" className="btn" onClick={onRetry}>Try again</button></p>}
        </div>
      )}
      {!busy && r && res && (
        <>
          {res.routes.length > 1 && (
            <div className="seg route-switch" role="group" aria-label="Routes">
              {res.routes.map((x, i) => <button key={x.name} type="button" aria-pressed={i === pick} onClick={() => onPick(i)}>{x.name}</button>)}
            </div>
          )}
          {res.hubs.map((h) => (
            <p key={h.id} className="small muted">{plural(h.routes, "more route goes", "more routes go")} through {h.why}, so {h.routes === 1 ? "that route is" : "those routes are"} not shown.</p>
          ))}
          {added > 0 && (
            <p className="small">{plural(added, "dot", "dots")} added to show this route. <button type="button" className="linkish" onClick={onUndo}>Undo</button></p>
          )}
          {uses.length > 0 && <p className="small muted">This route uses {uses.join(" and ")}, which {uses.length === 1 ? "is" : "are"} switched off or hidden in the drawing. They show while the route is open.</p>}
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
                  <Payments s={s} />
                </div>
              </li>
            ))}
          </ol>
          <WhyItMatters r={r} />
          <p className="sr-only" aria-live="polite">{live}</p>
        </>
      )}
      <p><button type="button" className="btn" onClick={onClose}>Close the route</button></p>
    </section>
  );
}
