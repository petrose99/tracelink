// Tracelink runs nine relationship checks (R1–R9), each a Cypher file in checks/ run on the Relate store.
// Their names, what each asks and what to rule out come from the server (meta.relChecks); this file holds only the
// words the pages share.

export type RelId = "R1" | "R2" | "R3" | "R4" | "R5" | "R6" | "R7" | "R8" | "R9";
/** Every check in Tracelink is a relationship check. */
export type CheckId = RelId;
export const REL_ORDER: RelId[] = ["R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8", "R9"];
export const isRel = (id: string): id is RelId => (REL_ORDER as string[]).includes(id);

/** What an information request asks for, whichever check fired. */
export const REL_ASK = [
  "Whether the firms named share owners, directors, managers or control, and since when.",
  "The agreements behind the payments and invoices between them, or with the party named.",
  "If the firms are related, the related-party note in each company income tax return for the years named.",
];

/** The data each check reads, in plain words (shown on the Checks page). */
export const REL_READS: Record<RelId, string> = {
  R1: "Bank payments, withholding tax returns and company income tax returns.",
  R2: "The company register (owners), customs declarations and company income tax returns.",
  R3: "Customs declarations: importer, supplier and clearing agent.",
  R4: "The company register (directors), bank payments and company income tax returns.",
  R5: "The taxpayer register (addresses), the bank account register and bank payments.",
  R6: "Bank payments.",
  R7: "Bank payments.",
  R8: "The company register (directors and registration dates), tax returns and the taxpayer account.",
  R9: "Customs declarations, invoices and bank payments.",
};

export type Lever = "no_action" | "info_request";
export type Lane = "group";

export const INFO_REQUEST = "Information request: ask the firm for facts and documents before any audit.";

export const LEVERS: Record<Lever, { label: string; what: string }> = {
  no_action: { label: "No action", what: "No check fired on this firm. Nothing to send." },
  info_request: { label: "Information request", what: INFO_REQUEST + " A pattern is a question, not a finding." },
};

export const LANES: Record<Lane, { label: string; what: string }> = {
  group: {
    label: "Group of firms",
    what: "A relationship check found a pattern across firms. The group is one case: one information request goes to one member, and no money is counted.",
  },
};

/** The words the app uses that need a definition. Shown on the About page and when a term is pressed. */
export const GLOSSARY: { term: string; def: string }[] = [
  { term: "Relationship check", def: "R1–R9: a Cypher query on the Relate graph that finds firms linked in a way they did not declare (shared directors, addresses, accounts, payees or agents, circular or pass-through payments). A hit is a question, not a finding." },
  { term: "Group case", def: "Firms one or more relationship checks link, handled as one case: one information request goes to the member with the most money on the pattern, and the others are not contacted for it." },
  { term: "Information request", def: INFO_REQUEST },
  { term: "Proof record", def: "A record in the graph that a check cites: a payment, a customs declaration, an invoice, a return, or a register entry. Every hit names its records, so an officer can check each claim." },
  { term: "Slot", def: "Officers can ask a few cases each month. Cases are ordered by the largest amount behind them; the first five take this month's slots, the rest wait." },
  { term: "Outcome", def: "What checking found for a check: confirmed, explained (with the lawful reason), not found, no reply, or could not check. Each names the source used and the date." },
  { term: "Random draw", def: "A case picked at random below the line, not because a check ranked it, so the checks can be compared with chance. Its outcomes are kept apart for that comparison." },
  { term: "Possible link", def: "A link a model suggests between two firms that no record shows. It is a question to ask, never a finding." },
];

export const TERM_TITLE: Record<string, string> = Object.fromEntries(GLOSSARY.map((g) => [g.term, g.def]));
