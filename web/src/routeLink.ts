/**
 * The route deep link (4zz; plan-fit-review.md): `#/case/NV-T-047?route=NV-T-048` opens the case page with the route
 * from that record to the case firm. "See the route" on the case page's "Why these firms are linked" lines and on
 * Brief me lines uses it, so the link can be shared or kept. A second click on the same link opens the route again.
 */
export const ROUTE_EVENT = "tracelink:route";

/** The record the hash asks a route from, or null. */
export function routeParam(hash = typeof window === "undefined" ? "" : window.location.hash): string | null {
  const qs = hash.split("?")[1];
  return qs ? new URLSearchParams(qs).get("route") : null;
}

export const routeHref = (caseRef: string, from: string) => `#/case/${caseRef}?route=${encodeURIComponent(from)}`;

/** Follow the link; when the hash is already this one, ask again (no hashchange fires). */
export function openRoute(ev: { preventDefault(): void }, caseRef: string, from: string) {
  ev.preventDefault();
  const href = routeHref(caseRef, from);
  if (window.location.hash === href) window.dispatchEvent(new CustomEvent(ROUTE_EVENT));
  else window.location.hash = href;
}

/** Closing the route takes `?route=` off the address without a page change, so a reload does not open it again. */
export function dropRouteParam() {
  if (typeof window === "undefined" || !routeParam()) return;
  const h = window.location.hash.split("?")[0];
  window.history.replaceState(null, "", h || "#/");
}
