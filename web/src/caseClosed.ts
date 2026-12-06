import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { CASE_CLOSED, caseCopy, reclose, type CaseCopy } from "./data";
import type { Closed } from "./closing";

/** Whether the case page's firm is closed (step 4zv): its copy sealed with an outcome. Looks again when the case is
 * closed on the page. On the static site a case closed earlier in this browser is closed again after a reload. */
export interface CaseClosedState { firm: string; copy: CaseCopy | null; closed: Closed | null; sealed: boolean }

export function useCaseClosedState(firm: string): CaseClosedState {
  const [copy, setCopy] = useState<CaseCopy | null>(null);
  const look = useCallback(async () => {
    let r = await caseCopy(firm, "status");
    if (r.ok && r.data.state === "none") r = await caseCopy(firm, "open");
    if (r.ok && r.data.state === "open") r = (await reclose(firm)) ?? r;
    return r.ok ? r.data : null;
  }, [firm]);
  useEffect(() => {
    let live = true;
    setCopy(null);
    look().then((c) => { if (live) setCopy(c); });
    const again = (e: Event) => { if ((e as CustomEvent).detail === firm) look().then((c) => { if (live) setCopy(c); }); };
    window.addEventListener(CASE_CLOSED, again);
    return () => { live = false; window.removeEventListener(CASE_CLOSED, again); };
  }, [firm, look]);
  const closed = copy?.seal?.outcome ?? copy?.closed ?? null;
  return { firm, copy, closed, sealed: copy?.state === "sealed" };
}

export const CaseClosedCtx = createContext<CaseClosedState | null>(null);
export const useCaseClosed = () => useContext(CaseClosedCtx);
