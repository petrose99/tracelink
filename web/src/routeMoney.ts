/**
 * Follow the money (step 4zz; i2-borrow-ux.md 3.3, i2's Find Path direction and sequential events): which routes keep
 * a payment step when the money must run one way, and, on a case where money moved in a chain (R6, R7), each payment
 * step's first payment on or after the one before. A view of the routes Relate gave; nothing is asked again.
 *
 * A route is read from its `to` end (the case firm, stops[0]) out to the dot asked about (the last stop). "toCase"
 * keeps payments that run from the far end towards the case firm, step by step; "fromCase" the other way.
 */
import type { Route, RoutePayment, RouteStep } from "./data";
import { money, span, times } from "./relate/routes";

export type MoneyWay = "either" | "toCase" | "fromCase";
/** Checks whose finding is money moving in a chain: the date-order box shows only on their cases. */
export const CHAIN_CHECKS = ["R6", "R7"];

export const hasPayments = (r: Route) => r.steps.some((s) => s.kind === "payments");

/** A payment step's words for just these payments (the same sentence routes.py writes). */
function payText(s: RouteStep, pays: RoutePayment[], names: Record<string, string>): string {
  const nm = (id: string | null) => (id ? names[id] ?? id : "?");
  const total = Math.round(pays.reduce((a, p) => a + p.amount, 0) * 100) / 100;
  const dirs = new Set(pays.map((p) => `${p.from}|${p.to}`));
  const when = span(pays.map((p) => p.date));
  const [a, b] = s.stops;
  let t = dirs.size > 1
    ? `${nm(a)} and ${nm(b)} paid each other ${times(pays.length)} ${when}: ${money(total)}.`
    : `${nm(pays[0].from)} paid ${nm(pays[0].to)} ${times(pays.length)} ${when}: ${money(total)}.`;
  const notes = new Set(pays.map((p) => p.note));
  if (notes.size === 1 && !notes.has(null)) t += pays.length > 1 ? ` Each payment says "${[...notes][0]}".` : ` The payment says "${[...notes][0]}".`;
  return t;
}

/** One route under Follow the money, or null when it has no payment that way (or not in date order). */
export function followMoney(r: Route, way: MoneyWay, inOrder: boolean, names: Record<string, string>): Route | null {
  if (way === "either" && !inOrder) return r;
  if (!hasPayments(r)) return null;
  const steps: RouteStep[] = [];
  for (const s of r.steps) {
    if (s.kind !== "payments" || !s.payments) { steps.push(s); continue; }
    const [near, far] = s.stops;                               // near: the case side of this step
    const pays = way === "either" ? s.payments
      : s.payments.filter((p) => (way === "toCase" ? p.from === far && p.to === near : p.from === near && p.to === far));
    if (!pays.length) return null;
    if (pays.length === s.payments.length) { steps.push(s); continue; }
    const ids = new Set(pays.map((p) => p.id));
    steps.push({
      ...s, payments: pays, text: payText(s, pays, names),
      totals: (s.totals ?? []).filter((t) => pays.some((p) => p.from === t.from && p.to === t.to)),
      sources: s.sources.map((x) => (x.prefix === "bank-feed" ? { ...x, ids: x.ids.filter((i) => ids.has(i)),
        label: `Bank payments · ${pays.length} record${pays.length === 1 ? "" : "s"}` } : x)),
      records: s.records.filter((x) => !s.payments!.some((p) => p.id === x) || ids.has(x)),
    });
  }
  if (inOrder && !datesRun(steps, way)) return null;
  return { ...r, steps };
}

/** Each payment step's first payment on or after the previous step's, in the order the money runs. */
export function datesRun(steps: RouteStep[], way: MoneyWay): boolean {
  const firsts = steps.filter((s) => s.kind === "payments" && s.payments?.length)
    .map((s) => s.payments!.map((p) => p.date ?? "").filter(Boolean).sort()[0] ?? "");
  const up = (xs: string[]) => xs.every((x, i) => i === 0 || x >= xs[i - 1]);
  // fromCase: money leaves the case firm first, so steps run in route order; toCase: from the far end inwards
  if (way === "fromCase") return up(firsts);
  if (way === "toCase") return up([...firsts].reverse());
  return up(firsts) || up([...firsts].reverse());
}

export interface RouteView { tie: number | null; way: MoneyWay; inOrder: boolean }
export const PLAIN_VIEW: RouteView = { tie: null, way: "either", inOrder: false };

/** The routes the panel offers: Relate's (a tie swapped in for the last one shown), under Follow the money. */
export function routeList(res: { routes: Route[]; ties?: Route[]; names?: Record<string, string> }, v: RouteView): Route[] {
  const base = [...res.routes];
  const tie = v.tie != null ? res.ties?.[v.tie] : undefined;
  if (tie && base.length) base[base.length - 1] = tie;
  return base.map((r) => followMoney(r, v.way, v.inOrder, res.names ?? {})).filter((r): r is Route => !!r);
}
