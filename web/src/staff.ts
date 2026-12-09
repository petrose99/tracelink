import { useEffect, useState } from "react";

/** Two people you can see (step ro1; tracelink/staff.py): the analyst prepares a case, the officer decides it.
 * The header switch picks who is working; it is kept in this browser and sent with every write (X-Tracelink-As),
 * and the server refuses an action of the other role's part. A demo switch, not a sign-in: a real office signs
 * people in. */

export type Role = "analyst" | "officer";
export interface Staff { role: Role; name: string; label: string; part: "prepare" | "decide"; does: string }

export const STAFF: Record<Role, Staff> = {
  analyst: { role: "analyst", name: "Ana Lind", label: "Ana Lind, analyst", part: "prepare", does: "prepares cases: judges the possible links and hands the case over" },
  officer: { role: "officer", name: "Ben Okoro", label: "Ben Okoro, officer", part: "decide", does: "decides cases: asks the firm and closes the case" },
};
export const ROLES: Role[] = ["analyst", "officer"];
export const DEMO_SWITCH = "A demo switch: anyone at this computer can play either person. A real office signs people in.";

const KEY = "tracelink.workingAs";
const EVENT = "tracelink-role";

export function currentRole(): Role {
  try {
    const r = localStorage.getItem(KEY);
    return r === "officer" || r === "analyst" ? r : "analyst";
  } catch {
    return "analyst";
  }
}

export function setRole(r: Role) {
  try { localStorage.setItem(KEY, r); } catch { /* kept for this page only */ }
  window.dispatchEvent(new CustomEvent(EVENT, { detail: r }));
}

/** The header to send with a write, so the server knows who is working. */
export const asHeader = (): Record<string, string> => ({ "X-Tracelink-As": currentRole() });

/** The person working now, kept in step with the header switch (and other tabs). */
export function useRole(): Role {
  const [r, setR] = useState<Role>(currentRole);
  useEffect(() => {
    const on = () => setR(currentRole());
    window.addEventListener(EVENT, on);
    window.addEventListener("storage", on);
    return () => { window.removeEventListener(EVENT, on); window.removeEventListener("storage", on); };
  }, []);
  return r;
}

/** The person a record names: the staff label, "you" for this computer's old default, or the name as written. */
export function personName(name: string | null | undefined): string {
  if (!name || name === "officer on this computer") return "you";
  return name;
}

/** "This is the officer's part. Switch to Ben Okoro, officer, to decide." */
export function otherPartLine(needed: Role, doing: string): string {
  return `This is the ${needed}'s part. Switch to ${STAFF[needed].label}, to ${doing}.`;
}

/** Which role does each action (as tracelink/staff.py ACTION_ROLE); "agent" belongs to the part the case is in. */
export const ACTION_ROLE: Record<string, Role> = {
  decide: "analyst", match: "analyst", handover: "analyst",
  sendback: "officer", firstlook: "officer", brief: "officer", letter: "officer", close: "officer", reopen: "officer",
};
const DOING: Record<string, string> = {
  decide: "judge a link", match: "judge a link", handover: "hand the case over", sendback: "send the case back",
  firstlook: "answer the first question", brief: "ask for a case brief", letter: "work on the letter", close: "close the case", reopen: "open a second review",
};

/** The refusal the server would give for `action` as the person working now, or null (the static site uses it too). */
export function roleRefusal(action: string): string | null {
  const needed = ACTION_ROLE[action];
  return needed && needed !== currentRole() ? otherPartLine(needed, DOING[action] ?? action) : null;
}

/** The person to record on the static site, where no server names them. */
export const workingLabel = () => STAFF[currentRole()].label;
