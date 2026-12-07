import { useState, type ReactNode } from "react";
import { LANES, LEVERS, TERM_TITLE, type Lane, type Lever, type RelId } from "./checks";

export function LeverBadge({ lever }: { lever: Lever; lane?: Lane | null }) {
  const tone = lever === "no_action" ? "outline" : "";
  return <span className={`badge lever-badge ${tone}`} title={LEVERS[lever].what}>{LEVERS[lever].label}</span>;
}

/** A word that shows its glossary definition when pressed (keyboard and touch too). */
export function Term({ t, children }: { t: string; children?: ReactNode }) {
  return <Toggle label={children ?? t} def={TERM_TITLE[t] ?? t} />;
}

function Toggle({ label, def }: { label: ReactNode; def: string }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" className="term" aria-expanded={open} onClick={() => setOpen(!open)}>{label}</button>
      {open && <span className="note-line"> ({def})</span>}
    </>
  );
}

export function CheckChips({ rel = [], relNames = {} }: { rel?: RelId[]; relNames?: Partial<Record<RelId, string>> }) {
  return (
    <span className="chips">
      {rel.map((id) => (
        <span key={id} className="badge outline" title={`${relNames[id] ?? "Relationship check"}: ${LANES.group.what}`}>
          <span className="mono" style={{ fontSize: 11 }}>{id}</span>
          <span>· {relNames[id] ?? "relationship"}</span>
        </span>
      ))}
    </span>
  );
}

/** A check's text as the app shows it (fx1): R6's "A -> B -> C" reads with an arrow, and a screen reader says "to".
 * Only the display changes; the check's own output text stays as it is. */
export function Arrows({ text }: { text: string }) {
  const parts = text.split(" -> ");
  if (parts.length === 1) return <>{text}</>;
  return <>{parts.map((x, i) => <span key={i}>{i > 0 && <><span aria-hidden="true"> → </span><span className="sr-only"> to </span></>}{x}</span>)}</>;
}

/** Scroll to a fired check's card on the case page (#card-R4) and focus it, without changing the hash route. */
export function jumpToCard(e: React.MouseEvent, id: string) {
  e.preventDefault();
  const el = document.getElementById(`card-${id}`);
  el?.scrollIntoView({ behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start" });
  el?.focus({ preventScroll: true });
}
