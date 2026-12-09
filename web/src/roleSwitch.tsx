import { DEMO_SWITCH, ROLES, STAFF, setRole, useRole, type Role } from "./staff";

/** "Working as": the two demo staff in the header (step ro1). Kept in this browser; a demo switch, not a sign-in. */
export function RoleSwitch() {
  const now = useRole();
  return (
    <div className="role-switch" role="group" aria-label="Working as" aria-describedby="role-switch-note" title={DEMO_SWITCH}>
      <span className="role-switch-label" aria-hidden="true">Working as</span>
      {ROLES.map((r) => (
        <button key={r} type="button" className="role-btn" aria-pressed={now === r} onClick={() => setRole(r)}>
          <span className="role-name">{STAFF[r].name}</span><span className="sr-only">, </span><span className="role-role">{r}</span>
        </button>
      ))}
      <span id="role-switch-note" className="sr-only">{DEMO_SWITCH}</span>
    </div>
  );
}

/** One plain line when the part on screen is the other person's: what it is and a button to switch. The content
 * stays on the page; only the actions wait. Null when the person working now does this part. */
export function RoleNote({ needed, doing, id }: { needed: Role; doing: string; id?: string }) {
  const now = useRole();
  if (now === needed) return null;
  const s = STAFF[needed];
  return (
    <p className="role-note small" id={id}>
      This is the {needed}’s part, read-only for {STAFF[now].label}.{" "}
      <span className="nw"><button type="button" className="linkish" onClick={() => setRole(needed)}>Switch to {s.label}</button>,</span> to {doing}.
    </p>
  );
}
