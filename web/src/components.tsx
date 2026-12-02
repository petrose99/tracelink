import { useState, type ReactNode } from "react";
import { LANES, LEVERS, TERM_TITLE, type Lane, type Lever, type RelId } from "./checks";

export function LeverBadge({ lever }: { lever: Lever; lane?: Lane | null }) {
  const tone = lever === "no_action" ? "outline" : "";
  return <span className={`badge lever-badge ${tone}`} title={LEVERS[lever].what}>{LEVERS[lever].label}</span>;
}

/** A word that shows its glossary definition when pressed (keyboard and touch too; see the glossary on the About page). */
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
