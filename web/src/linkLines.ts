import type { ProofRef } from "./data";

/* Records in words, for the case page (no JSX, so tests run it under node --experimental-strip-types). */

/** A record's name in words: its id for a node (PAY-00061), or what the link joins for a register entry. */
export function recordName(r: ProofRef): string {
  const rec = r.rec ?? "";
  const i = rec.indexOf(":");
  if (i < 0) return rec;
  const val = (k: string) => r.c.find(([col]) => col === k)?.[2];
  const holder = val("holder"), role = val("role"), party = val("party");
  if (typeof holder === "string" && typeof role === "string" && typeof party === "string") return `${holder}, ${role} of ${party}`;
  const parts = rec.slice(i + 1).split(":");
  if (parts[parts.length - 1] === "related") return `${parts[0]}, related parties`;
  if (parts[parts.length - 1] === "payee") return `${parts[0]}, payees`;
  return parts.join(" to ");
}

/** "Why these firms are linked" (4p): the cited records folded into one line per link, each with the records it rests on.
 * Payments between the same two parties make one line; so do one firm's customs declarations or invoices. */
export interface LinkLine { key: string; text: string; recs: string[]; firms: string[];
  /** The parties the line joins, the one to route from first (a register entry: the firm, then its holder). */
  parties: string[] }
export function linkLines(refs: ProofRef[], names: Record<string, string> = {}): LinkLine[] {
  // A party outside the register (FP-…, NV-A-…) reads by its name, as on the drawing; firms keep their reference (a link).
  const nm = (id: string) => (/^NV-T-\d+$/.test(id) ? id : names[id] ?? id);
  const out = new Map<string, Omit<LinkLine, "parties"> & { parties: string[]; n: number; sum: number; kind: string }>();
  const v = (r: ProofRef, k: string) => r.c.find(([col]) => col === k)?.[2] ?? null;
  // Whole XTS cut the way the checks write them (Cypher toInteger), so a sum reads the same here as in the worklist.
  const xts = (n: number) => `${Math.trunc(n).toLocaleString("en")} XTS`;
  const plural = (n: number, one: string, many: string) => (n === 1 ? `1 ${one}` : `${n} ${many}`);
  for (const r of refs) {
    const party = String(v(r, "party") ?? "");
    const amount = Number(v(r, "amount") ?? 0) || 0;
    // A register row has no id of its own: cite it by the two parties it joins, and its date.
    const id = r.rec?.includes(":") ? `${r.s.toLowerCase()} row ${r.rec.split(":").slice(1).join("/")}${r.p ? `, ${r.p}` : ""}` : recordName(r);
    let key = "", text = "", firms: string[] = [party], parties: string[] = [party];
    const to = v(r, "paid to"), holder = v(r, "holder"), role = v(r, "role");
    if (r.s === "Bank payment" && to) { key = `pay:${party}>${to}`; firms = [party, String(to)]; parties = firms; }
    else if (holder && role) {
      const share = v(r, "share %");
      key = `reg:${r.rec}`;
      parties = [party, String(holder)];
      const who = v(r, "holder name");
      text = `${who ? `${who} (${holder})` : holder} is ${role === "owner" ? `owner${share ? ` of ${share}%` : ""}` : role} of ${party}`;
    } else if (r.s === "Customs declaration" || r.s === "Invoice") key = `${r.s}:${party}`;
    else if (r.s === "Foreign party" || r.s === "Clearing agent") {
      key = `who:${party}`;
      const country = v(r, "country");
      const named = names[party] ?? v(r, "name");
      text = named
        ? `${named} is ${r.s === "Clearing agent" ? "the clearing agent" : country ? `a party abroad (${country})` : "a party outside the register"}`
        : `${party} is named on the records`;
    } else if (r.s === "Taxpayer account entry") { key = `led:${r.rec}`; text = `${party} owes ${xts(amount)}${v(r, "tax") ? ` ${v(r, "tax")}` : ""} on its taxpayer account`; }
    else if (r.s === "Taxpayer register" && v(r, "address")) { key = `adr:${party}`; text = `${party} is registered at ${v(r, "address")}`; }
    else { key = `${r.s}:${party}`; }
    const line = out.get(key) ?? { key, text, recs: [], firms, parties, n: 0, sum: 0, kind: r.s };
    line.n += 1; line.sum += amount;
    if (!line.recs.includes(id)) line.recs.push(id);
    out.set(key, line);
  }
  return [...out.values()].map((l) => {
    let text = l.text;
    if (!text && l.kind === "Bank payment") text = `${nm(l.firms[0])} paid ${nm(l.firms[1])} ${xts(l.sum)} in ${plural(l.n, "bank payment", "bank payments")}`;
    else if (!text && l.kind === "Customs declaration") text = `${l.firms[0]} declared imports worth ${xts(l.sum)} in ${plural(l.n, "customs declaration", "customs declarations")}`;
    else if (!text && l.kind === "Invoice") text = `${l.firms[0]} holds ${plural(l.n, "invoice", "invoices")} worth ${xts(l.sum)}`;
    else if (!text) text = `${nm(l.firms[0])}: ${plural(l.n, l.kind.toLowerCase(), l.kind.toLowerCase() + "s")}`;
    return { key: l.key, text, recs: l.recs, firms: l.firms, parties: l.parties };
  });
}

