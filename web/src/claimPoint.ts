import { createContext, useContext, useEffect, useMemo, useState } from "react";
import type { Brief, Drawing } from "./data";

/* 4y: point at a line of the case brief, see its records in the case drawing. One line at a time: hovered or focused
 * (a preview) or pressed (it stays lit until pressed again or Esc). The drawing lights exactly the records the line
 * cites, and the parties at either end; everything else fades. */

/** A brief line being pointed at: its key ("findings:0"), its words, and the records it cites. */
export interface Pointed { key: string; text: string; refs: string[] }

/** What a line lights in a drawing: dots and lines by key, and the cited records that are not lines or dots there. */
export interface Lit { nodes: string[]; edges: string[]; drawn: string[]; missing: string[] }

/** The dots and lines of `d` that the records `refs` are: a line whose records include a cited id (and its two ends),
 * a dot that is the cited record itself, and for a cited record not drawn as a line, the parties its card names. */
export function litFor(d: Drawing, refs: string[], records: Brief["records"]): Lit {
  const want = new Set(refs);
  const nodes = new Set<string>(), edges = new Set<string>(), drawn = new Set<string>();
  const dotOf = (id: string) => d.nodes.find((n) => n.ref === id || n.key === `firm:${id}` || n.key === `thing:${id}`);
  for (const e of d.edges) {
    const hit = e.records.filter((r) => want.has(r));
    if (!hit.length) continue;
    edges.add(e.key); nodes.add(e.from); nodes.add(e.to);
    hit.forEach((r) => drawn.add(r));
  }
  for (const r of refs) {
    const n = dotOf(r);
    if (n) { nodes.add(n.key); drawn.add(r); continue; }
    if (drawn.has(r)) continue;
    const link = records[r]?.link;
    for (const end of link ? [link.from, link.to] : []) { const m = dotOf(end); if (m) nodes.add(m.key); }
  }
  return { nodes: [...nodes], edges: [...edges], drawn: refs.filter((r) => drawn.has(r)), missing: refs.filter((r) => !drawn.has(r)) };
}

export interface ClaimPoint {
  brief: Brief | null; setBrief: (b: Brief | null) => void;
  /** The last brief made by "Brief me" on this page (never an Ask answer): it feeds the letter and clears the nudge (4zq). */
  briefed: Brief | null;
  pinned: Pointed | null; setPinned: (p: Pointed | null) => void;
  hover: Pointed | null; setHover: (p: Pointed | null) => void;
  /** The drawing sits beside the brief (wide screens); on narrow ones a pressed line opens its record list instead. */
  wide: boolean;
}

export const WIDE_MEDIA = "(min-width: 1001px)";
export const ClaimPointCtx = createContext<ClaimPoint | null>(null);
export const useClaimPoint = () => useContext(ClaimPointCtx);

/** The case page's state for pointing at brief lines; cleared when the firm changes. Esc anywhere clears a pressed line. */
export function useClaimPointState(firm: string): ClaimPoint {
  const [brief, setBrief] = useState<Brief | null>(null);
  const [briefed, setBriefed] = useState<Brief | null>(null);
  const [pinned, setPinned] = useState<Pointed | null>(null);
  const [hover, setHover] = useState<Pointed | null>(null);
  const [wide, setWide] = useState(() => typeof matchMedia === "function" && matchMedia(WIDE_MEDIA).matches);
  useEffect(() => {
    if (typeof matchMedia !== "function") return;
    const m = matchMedia(WIDE_MEDIA);
    const on = () => setWide(m.matches);
    m.addEventListener("change", on);
    return () => m.removeEventListener("change", on);
  }, []);
  useEffect(() => { setBrief(null); setBriefed(null); setPinned(null); setHover(null); }, [firm]);
  useEffect(() => { setPinned(null); setHover(null); if (brief && brief.question == null) setBriefed(brief); }, [brief]);
  useEffect(() => {
    if (!pinned && !hover) return;
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") { setPinned(null); setHover(null); } };
    document.addEventListener("keydown", esc);
    return () => document.removeEventListener("keydown", esc);
  }, [pinned, hover]);
  return useMemo(() => ({ brief, setBrief, briefed, pinned, setPinned, hover, setHover, wide }), [brief, briefed, pinned, hover, wide]);
}
