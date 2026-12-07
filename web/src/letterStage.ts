/* The information request's letter stage (step 4zv part 2; spec letter-stage-ux.md in the planning notes).
 *
 * The letter is built from the case brief: its records, its "What to ask the firm" questions (the ticked ones) and its
 * "What the firm may say" lines. Six parts with fixed headings; the officer edits the text under a heading, never the
 * heading. Records are named in the firm's own terms (date, amount, other party), never by the office's record ids,
 * and only records the firm can see: its own payments, returns, customs entries, invoices and tax account, and the
 * public registers. A firm never reads another firm's bank lines or returns.
 *
 * Four checks before sign-off (re-run on every edit). The fingerprint is the SHA-256 of the letter's text as signed,
 * with the answer date still as DUE_SLOT: the date is a stamp, filled in when the letter is marked sent (28 days on).
 * The same rules on the server: tracelink/letter.py. */
import type { Brief, BriefRecord, CaseGuess, Hit } from "./data";
import type { LetterAsk } from "./letter";

export const HEADINGS = ["Why we are writing", "What we would like to know", "What to send", "If there is a lawful reason", "Please answer by", "What happens next"] as const;
export const ANSWER_DAYS = 28;
export const DUE_SLOT = "{28 days after it is sent}";
export const NEXT_TEXT =
  "When we have your answer, we will tell you in writing whether we need anything else. If we do not hear from you by that date, we will decide on the records we already hold, and we may write to you again.";
const OFFICER_MAX = 60;
export const DEFAULT_OFFICER = "officer on this computer";

/** Why a pattern matters, in tax words, one sentence per check (said once in "Why we are writing"). */
const WHY: Record<string, string> = {
  R1: "Payments abroad to a party connected to you can be payments to a related party.",
  R2: "A foreign shareholder that also supplies your imports is a related party, and its prices must be the prices unrelated firms would agree.",
  R3: "Importers that share a clearing agent and a supplier can be related parties.",
  R4: "A director in common can make two firms related parties.",
  R5: "Firms at one address that trade with each other can be related parties.",
  R6: "Money that goes round a circle of firms and comes back may not be payment for goods or services.",
  R7: "Money that passes straight through a firm can mean the firm acts for someone else.",
  R8: "A firm that carries on another firm's business can be liable for that firm's unpaid tax.",
  R9: "Paying a supplier more than the value declared at customs can mean the customs value was too low.",
};

/** Record kinds that are public (a register) or a party named on records, not another firm's private record. */
const PUBLIC = new Set(["Register row", "Company register", "Taxpayer register", "Taxpayer", "ForeignParty", "Foreign party", "ClearingAgent", "Clearing agent"]);

export interface LetterRecord { id: string; words: string; seen: boolean; owner: string | null }
export interface LetterQuestion { text: string; records: LetterRecord[]; off: string[]; documents: string[]; check?: string }
export interface LetterDraft { ref: string; to: string; toName: string; why: string; questions: LetterQuestion[]; send: string; lawful: string; next: string }
export type LetterStateName = "draft" | "signed" | "sent";
/** The second look (letter-stage-ux.md §4–§6): none, asked of a colleague, their result, changed after it, or waived. */
export type LookStateName = "none" | "asked" | "agreed" | "change" | "stopped" | "stale" | "waived";
export interface LookFields {
  look?: LookStateName; lookRule?: string; lookRuleKind?: "match" | "link"; lookOf?: string; lookAskedBy?: string; lookAskedAt?: string;
  lookBy?: string; lookAt?: string; lookLine?: string; lookSha?: string; noLook?: string; noLookBy?: string; noLookAt?: string;
}
const LOOK_KEYS = ["look", "lookRule", "lookRuleKind", "lookOf", "lookAskedBy", "lookAskedAt", "lookBy", "lookAt", "lookLine", "lookSha", "noLook", "noLookBy", "noLookAt"] as const;
export interface LetterState extends LookFields {
  state: LetterStateName; text?: string | null; sha?: string | null; signedBy?: string | null; signedAt?: string | null;
  sentBy?: string | null; sentAt?: string | null; due?: string | null; sealed?: boolean; inBrowser?: boolean; line?: string;
}
export type LetterAction = "signoff" | "change" | "sent" | "ask" | "look" | "nolook";
export interface LetterBody { action: LetterAction; text?: string; officer?: string; reviewer?: string; result?: "agree" | "change" | "stop"; line?: string; reason?: string }
export interface LetterEntry {
  at: string; case: string; decision: "letter"; step: LetterAction; officer: string; letterSha: string; due?: string; line: string;
  reviewer?: string; result?: string; reason?: string;
}
export interface SignCheck { key: "brief" | "records" | "guesses" | "parts"; label: string; ok: boolean; fails: string[] }

const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
/** "2025-02-01" → "1 February 2025"; "2025-12" or 202512 → "December 2025". */
export function dayWords(d: unknown): string {
  const s = String(d ?? "");
  let m = /^(\d{4})-(\d{2})-(\d{2})/.exec(s);
  if (m) return `${Number(m[3])} ${MONTHS[Number(m[2]) - 1]} ${m[1]}`;
  m = /^(\d{4})-?(\d{2})$/.exec(s);
  if (m) return `${MONTHS[Number(m[2]) - 1]} ${m[1]}`;
  return s;
}
const xts = (x: unknown) => `${Number(x).toLocaleString("en-GB", { minimumFractionDigits: Number.isInteger(Number(x)) ? 0 : 2, maximumFractionDigits: 2 })} XTS`;
const year = (d: unknown) => String(d ?? "").slice(0, 4);
const years = (ds: unknown[]) => { const y = [...new Set(ds.map(year).filter(Boolean))].sort(); return y.length > 1 ? `${y[0]} to ${y[y.length - 1]}` : y[0] ?? ""; };
/** Office ids out of text the firm reads: "Zephyr Pharma (NV-T-048)" → "Zephyr Pharma". */
export const noIds = (t: string) => t.replace(/\s*\((?:NV-[A-Z]-\d+|[A-Z]{2,4}-\d{3,})\)/g, "");
const lc = (t: string) => (t ? t[0].toLowerCase() + t.slice(1) : t);

/** Who a record belongs to: the payer and payee of a payment, the party on a return, entry or invoice. */
function parties(id: string, rec: BriefRecord | undefined, proof: Map<string, string[]>): string[] {
  const out = new Set<string>(proof.get(id) ?? []);
  if (rec?.link) { out.add(rec.link.from); out.add(rec.link.to); }
  return [...out];
}

/** The hit records' parties from the case file (column "party" and "paid to"), by record id. */
export function proofParties(hits: Hit[]): Map<string, string[]> {
  const m = new Map<string, string[]>();
  for (const h of hits) for (const r of h.refs) {
    if (!r.rec) continue;
    const ps = r.c.filter(([k]) => k === "party" || k === "paid to").map(([, , v]) => String(v));
    m.set(r.rec, [...new Set([...(m.get(r.rec) ?? []), ...ps])]);
  }
  return m;
}

/** A record in the firm's terms. `firm`: the letter's addressee, so a payment reads "to X" or "from X". */
export function recordWords(rec: BriefRecord | undefined, firm: string, names: Record<string, string>): string {
  const n = (x: string | null | undefined) => (x ? names[x] ?? x : "another party");
  const v = rec?.values ?? {};
  const l = rec?.link;
  const k = rec?.kind ?? "";
  if (k === "Payment" && l) {
    const side = l.from === firm ? `to ${l.toName ?? n(l.to)}` : l.to === firm ? `from ${l.fromName ?? n(l.from)}` : `${l.fromName ?? n(l.from)} to ${l.toName ?? n(l.to)}`;
    return `${dayWords(v.valueDate)}, ${side}, ${xts(v.amount)}`;
  }
  if (k === "Register row" && l) {
    const since = l.type !== "LOCATED_AT" && v.validFrom ? `, since ${dayWords(v.validFrom)}` : "";
    if (l.type === "DIRECTS") return `Company register: ${l.fromName ?? n(l.from)}, director of ${l.toName ?? n(l.to)}${since}`;
    if (l.type === "OWNS") return `Company register: ${l.fromName ?? n(l.from)} owns ${v.sharePct != null ? `${v.sharePct}% of ` : "part of "}${l.toName ?? n(l.to)}${since}`;
    if (l.type === "LOCATED_AT") return `Taxpayer register: ${l.fromName ?? n(l.from)} at ${l.toName ?? n(l.to)}`;
    return `Register: ${l.fromName ?? n(l.from)} and ${l.toName ?? n(l.to)}${since}`;
  }
  if (k === "Declaration") return `Customs entry of ${dayWords(v.dateRegistered)}, ${v.units ?? "?"} units, customs value ${xts(v.customsValue)}`;
  if (k === "Invoice") return `Invoice ${v.invoiceNumber ?? ""} of ${dayWords(v.issueDate)}, ${xts(v.amount)}`.replace("  ", " ");
  if (k === "Return") return `${v.tax ?? "Tax"} return for ${dayWords(v.period)}, filed ${dayWords(v.filedAt)}`;
  if (k === "LedgerEntry") return `Tax account, ${v.tax ?? "tax"} for ${dayWords(v.period)}: ${xts(v.assessed)} assessed, ${xts(v.paid)} paid`;
  if (k === "ForeignParty") return `${v.label ?? "A party abroad"}${v.country ? `, abroad (${v.country})` : ", abroad"}`;
  if (k === "ClearingAgent") return `Clearing agent ${v.label ?? ""}`.trim();
  if (k === "Taxpayer") return String(v.label ?? "a registered firm");
  return `A record of ${dayWords(v.valueDate ?? v.date ?? v.period ?? "") || "an unknown date"}`;
}

/** The firm names a brief's records carry, by id. */
export function namesOf(brief: Brief): Record<string, string> {
  const names: Record<string, string> = {};
  for (const [id, r] of Object.entries(brief.records ?? {})) {
    if (r.kind === "Taxpayer" && r.values.label) names[id] = String(r.values.label);
    if (r.link) { if (r.link.fromName) names[r.link.from] = r.link.fromName; if (r.link.toName) names[r.link.to] = r.link.toName; }
  }
  // The brief's own lines name firms as "Kite Motors (NV-T-043)": a name for a firm none of its records carries.
  const lines = [...(brief.findings ?? []), ...(brief.may_say ?? [])].map((f) => f.text).concat((brief.ask ?? []).map((a) => a.question));
  for (const t of lines) for (const m of String(t).matchAll(/((?:[A-Z][\w&'.-]*\s){0,3}[A-Z][\w&'.-]*) \((NV-[A-Z]-\d+)\)/g)) names[m[2]] ??= m[1];
  return names;
}

function letterRecord(id: string, brief: Brief, firm: string, proof: Map<string, string[]>, names: Record<string, string>): LetterRecord {
  const rec = brief.records?.[id];
  const ps = parties(id, rec, proof);
  const seen = PUBLIC.has(rec?.kind ?? "") || ps.includes(firm);
  const owner = seen ? null : ps.filter((p) => p !== firm).map((p) => names[p] ?? "another party")[0] ?? null;
  return { id, words: recordWords(rec, firm, names), seen, owner };
}

/** "Why we are writing" from the records the firm can see, the patterns' reasons, and "a question, not a finding". */
function whyText(brief: Brief, firm: string, checks: string[], proof: Map<string, string[]>, names: Record<string, string>): string {
  const me = names[firm] ?? "your firm";
  const recs = Object.entries(brief.records ?? {}).filter(([id, r]) => PUBLIC.has(r.kind) || parties(id, r, proof).includes(firm));
  const out: string[] = [];
  const directs = new Map<string, string[]>();
  for (const [, r] of recs) {
    const l = r.link;
    if (r.kind !== "Register row" || !l) continue;
    const since = r.values.validFrom ? ` since ${dayWords(r.values.validFrom)}` : "";
    if (l.type === "DIRECTS") directs.set(l.fromName ?? l.from, [...(directs.get(l.fromName ?? l.from) ?? []), `${l.toName ?? l.to}${since}`]);
    else if (l.type === "OWNS") out.push(`The company register lists ${l.fromName ?? l.from} as owning ${r.values.sharePct != null ? `${r.values.sharePct}% of` : "part of"} ${l.toName ?? l.to}${since}.`);
    else if (l.type === "LOCATED_AT") out.push(`The taxpayer register gives ${l.toName ?? l.to} as the address of ${l.fromName ?? l.from}.`);
  }
  for (const [who, firms] of directs) out.unshift(`The company register lists ${who} as a director of ${firms.join(" and of ")}.`);
  const pays = new Map<string, { n: number; total: number; dates: unknown[] }>();
  for (const [, r] of recs) {
    if (r.kind !== "Payment" || !r.link) continue;
    const other = r.link.from === firm ? r.link.toName ?? r.link.to : r.link.fromName ?? r.link.from;
    const p = pays.get(other) ?? { n: 0, total: 0, dates: [] };
    p.n += 1; p.total += Number(r.values.amount ?? 0); p.dates.push(r.values.valueDate);
    pays.set(other, p);
  }
  for (const [other, p] of pays) out.push(`Your bank account shows ${p.n === 1 ? "one payment" : `${p.n} payments`} between ${me} and ${other} in ${years(p.dates)}, ${xts(p.total)} in all.`);
  const kinds: [string, string, (v: Record<string, unknown>) => number, string][] = [
    ["Declaration", "dateRegistered", (v) => Number(v.customsValue ?? 0), "customs entries"],
    ["Invoice", "issueDate", (v) => Number(v.amount ?? 0), "invoices"],
  ];
  for (const [kind, date, amt, what] of kinds) {
    const rs = recs.filter(([, r]) => r.kind === kind).map(([, r]) => r.values);
    if (rs.length) out.push(`Our records hold ${rs.length === 1 ? `one of your ${what}` : `${rs.length} of your ${what}`} from ${years(rs.map((v) => v[date]))}, ${xts(rs.reduce((s, v) => s + amt(v), 0))} in all.`);
  }
  for (const [, r] of recs.filter(([, r]) => r.kind === "Return").slice(0, 3)) out.push(`Your ${r.values.tax ?? ""} return for ${dayWords(r.values.period)} was filed on ${dayWords(r.values.filedAt)}.`.replace("  ", " "));
  for (const [, r] of recs.filter(([, r]) => r.kind === "LedgerEntry").slice(0, 3)) out.push(`Your tax account shows ${r.values.tax ?? "tax"} for ${dayWords(r.values.period)}: ${xts(r.values.assessed)} assessed and ${xts(r.values.paid)} paid.`);
  for (const c of [...new Set(checks)]) if (WHY[c]) out.push(WHY[c]);
  out.push("This is a question, not a finding: there may be a lawful reason, and we would like to hear it.");
  return out.join(" ");
}

/** "If there is a lawful reason" from the brief's "What the firm may say": "X. If so, Y." → "- If x, y". */
function lawfulText(brief: Brief): string {
  return (brief.may_say ?? []).map((m) => {
    const t = noIds(m.text).trim();
    const at = t.indexOf(" If so, ");
    if (at < 0) return `- ${t}`;
    return `- If ${lc(t.slice(0, at).replace(/\.$/, ""))}, ${t.slice(at + 8)}`;
  }).join("\n");
}

/** Registers first, in their own order, then the dated records oldest first: the order a firm reads its books in. */
function when(r: BriefRecord | undefined): string {
  if (!r || r.kind === "Register row") return "0";
  const v = r.values ?? {};
  return `1${String(v.valueDate ?? v.dateRegistered ?? v.issueDate ?? v.filedAt ?? v.period ?? "")}`;
}

/** The letter as first drafted from the brief. `asks`: the brief's questions the officer ticked (briefAsks). */
export function buildLetter(ref: string, firm: string, brief: Brief, hits: Hit[], asks: LetterAsk[]): LetterDraft {
  const proof = proofParties(hits);
  const names = { ...namesOf(brief), ...(brief.name ? { [firm]: brief.name } : {}) };
  const go = asks.filter((a) => !a.blocked);
  const questions = go.map((a) => ({
    text: noIds(a.question), documents: a.documents.map(noIds), off: [],
    records: [...a.refs].sort((x, y) => when(brief.records?.[x]).localeCompare(when(brief.records?.[y])))
      .map((id) => letterRecord(id, brief, firm, proof, names)),
    check: (a as LetterAsk & { check?: string }).check,
  }));
  const docs = [...new Set(questions.flatMap((q) => q.documents))];
  return {
    ref, to: firm, toName: names[firm] ?? firm,
    why: whyText(brief, firm, hits.map((h) => h.id), proof, names),
    questions, send: docs.map((d) => `- ${d}`).join("\n"), lawful: lawfulText(brief), next: NEXT_TEXT,
  };
}

/** The letter's text: what is signed and fingerprinted. The answer date stays DUE_SLOT until it is marked sent. */
export function letterText(d: LetterDraft): string {
  const qs = d.questions.map((q, i) => [`${i + 1}. ${q.text.trim()}`, ...q.records.filter((r) => !q.off.includes(r.id)).map((r) => `   ${r.words}`)].join("\n")).join("\n");
  return [
    "Norvale Revenue Office", `Reference: ${d.ref}`, "Subject: Request for information", "", `Dear ${d.toName},`, "",
    HEADINGS[0], d.why.trim(), "", HEADINGS[1], qs, "", HEADINGS[2], d.send.trim(), "", HEADINGS[3], d.lawful.trim(), "",
    HEADINGS[4], DUE_SLOT, "", HEADINGS[5], d.next.trim(), "", "Yours faithfully,", "Tax officer", "Made-up case: not for sending", "",
  ].join("\n");
}

/** The text with the answer date filled in, as the firm reads it once the letter is sent. */
export const withDue = (text: string, due: string | null | undefined) => (due ? text.replace(DUE_SLOT, dayWords(due)) : text);

/** Headings absent, out of order, or with nothing under them (tracelink/letter.py missing_parts). */
export function missingParts(text: string): string[] {
  const lines = text.split("\n").map((x) => x.trim());
  const at = HEADINGS.map((h) => { const i = lines.indexOf(h); return i < 0 ? null : i; });
  const bad: string[] = [];
  HEADINGS.forEach((h, i) => {
    const me = at[i];
    const prev = i ? at[i - 1] : null;
    if (me == null || (prev != null && me < prev)) { bad.push(h); return; }
    const nxt = at.slice(i + 1).filter((a): a is number => a != null && a > me);
    if (!lines.slice(me + 1, nxt.length ? Math.min(...nxt) : lines.length).some(Boolean)) bad.push(h);
  });
  return bad;
}

/** The four checks before sign-off. `brief`: the brief the letter is built from (null: none yet); `guesses`: the case's
 * suggestions. A line rests on a suggestion when it cites the suggestion itself. */
export function signOffChecks(d: LetterDraft | null, brief: Brief | null, guesses: CaseGuess[]): SignCheck[] {
  const changed = brief?.officeChanges?.count ?? 0;
  const c1: SignCheck = { key: "brief", label: "The case brief behind the letter is read and up to date", ok: !!brief && changed === 0,
    fails: !brief ? ["Make the case brief first (Brief me): the letter is built from it."]
      : changed ? [`${changed === 1 ? "One record" : `${changed} records`} changed in the office since this brief was written. Get changes, then Brief me again.`] : [] };
  const f2: string[] = [];
  const f3: string[] = [];
  (d?.questions ?? []).forEach((q, i) => {
    const on = q.records.filter((r) => !q.off.includes(r.id));
    if (!on.length) f2.push(`Question ${i + 1} cites no record. Add the record it rests on.`);
    for (const r of on.filter((r) => !r.seen))
      f2.push(r.owner ? `Question ${i + 1} cites a record that belongs to ${r.owner}: ${r.words}. Cite this firm's own record or the company register.`
                      : `Question ${i + 1} cites a record this firm may not hold: ${r.words}. Cite this firm's own record or the company register.`);
    for (const g of guesses) {
      if (!on.some((r) => r.id === g.guessId)) continue;
      if (g.status === "proposed") f3.push(`Line ${i + 1} under "${HEADINGS[1]}" rests on a possible link nobody has judged: "${g.says}". Judge it in the suggestions card or remove line ${i + 1}.`);
      if (g.status === "rejected") f3.push(`Line ${i + 1} under "${HEADINGS[1]}" rests on a link an officer ruled out${g.decidedAt ? ` on ${dayWords(g.decidedAt)}` : ""}: "${g.says}". Remove line ${i + 1}.`);
    }
  });
  if (d && !d.questions.length) f2.push("The letter asks nothing. Tick at least one question from the case brief.");
  const f4 = d ? missingParts(letterText(d)).map((h) => `The letter has no "${h}" part, or it is empty. Put the heading back with its text.`) : [];
  return [
    c1,
    { key: "records", label: "Every question cites records the firm can see", ok: !!d && !f2.length, fails: f2 },
    { key: "guesses", label: "No line rests on an unjudged or ruled-out link", ok: !!d && !f3.length, fails: f3 },
    { key: "parts", label: "The letter says why, by when, what next and how to show it is lawful", ok: !!d && !f4.length, fails: f4 },
  ];
}

async function sha256(text: string): Promise<string> {
  const b = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return [...new Uint8Array(b)].map((x) => x.toString(16).padStart(2, "0")).join("");
}
const stamp = () => new Date().toISOString().replace(/\.\d+Z$/, "Z");
/** The answer date: 28 days after the day the letter was marked sent (ISO date). */
export function dueFrom(sentAt: string): string {
  const d = new Date(`${sentAt.slice(0, 10)}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + ANSWER_DAYS);
  return d.toISOString().slice(0, 10);
}

const words = (v: unknown, most: number) => String(v ?? "").split(/\s+/).filter(Boolean).join(" ").slice(0, most);
const LINE_MAX = 200;
/** Typed names, compared without case or extra spaces (there is no sign-in). */
export const samePerson = (a: unknown, b: unknown) => words(a, OFFICER_MAX).toLowerCase() === words(b, OFFICER_MAX).toLowerCase();
const clean = <T extends object>(o: T): T => Object.fromEntries(Object.entries(o).filter(([, v]) => v !== null && v !== undefined)) as T;

/** Why the rule asks for a second look: the letter rests on a match or link the signer accepted themselves. */
export function lookRule(guesses: Pick<CaseGuess, "status" | "decidedBy" | "decidedAt" | "kind" | "a" | "b" | "aName" | "bName">[], signer: string): Pick<LookFields, "lookRule" | "lookRuleKind"> | null {
  const g = guesses.find((x) => x.status === "accepted" && samePerson(x.decidedBy, signer));
  if (!g) return null;
  const what = `${g.aName || g.a} and ${g.bName || g.b}, ${String(g.decidedAt ?? "").slice(0, 10)}`.replace(/, $/, "");
  return { lookRule: what, lookRuleKind: g.kind === "same" ? "match" : "link" };
}

/** Why Mark as sent waits on the second look, in plain words, or null (tracelink/letter.py waiting). */
export function lookWaiting(cur: LetterState): string | null {
  const lk = cur.look ?? "none";
  if (lk === "asked") return `wait for ${cur.lookOf}'s second look, or write why no one else can look`;
  if (lk === "change") return `${cur.lookBy} asked for a change; change the letter first`;
  if (lk === "stopped") return `${cur.lookBy} stopped the letter; change it, or close the case with another outcome`;
  if (lk === "stale") return "the letter changed after the second look; it needs a new look, or a line on why there is none";
  if (cur.lookRule && lk !== "agreed" && lk !== "waived") return "a second look is asked for: ask a colleague, or write why no one else can look";
  return null;
}

/** One step on the letter, in the browser (the static site): the same rules as tracelink/letter.py act. */
export async function letterAct(ref: string, cur: LetterState, body: LetterBody, guesses: CaseGuess[] = []): Promise<[LetterState, LetterEntry]> {
  const who = String(body.officer ?? "").split(/\s+/).filter(Boolean).join(" ").slice(0, OFFICER_MAX) || DEFAULT_OFFICER;
  const at = stamp();
  const e = (step: LetterEntry["step"], letterSha: string, line: string, extra: Partial<LetterEntry> = {}): LetterEntry =>
    ({ at, case: ref, decision: "letter", step, officer: who, letterSha, line, ...extra });
  if (body.action === "signoff") {
    if (cur.state !== "draft") throw new Error("this letter is already signed off; change it first");
    const text = String(body.text ?? "");
    const gone = missingParts(text);
    if (!text.trim()) throw new Error("send the letter's text");
    if (gone.length) throw new Error(`the letter has no ${gone.map((h) => `"${h}"`).join(", ")} part, or it is empty. Put the heading back with its text`);
    if (!text.includes(DUE_SLOT)) throw new Error(`the answer date is filled in when the letter is marked sent; leave ${DUE_SLOT}`);
    const s = await sha256(text);
    let next: LetterState = { state: "signed", text, sha: s, signedBy: who, signedAt: at, ...(lookRule(guesses, who) ?? {}) };
    const before = cur.look ?? "none";
    if (before === "asked") next = { ...next, look: "asked", lookOf: cur.lookOf, lookAskedBy: cur.lookAskedBy, lookAskedAt: cur.lookAskedAt };
    else if ((before === "agreed" || before === "change" || before === "stopped") && cur.lookSha === s)
      // signed again with the very text the colleague looked at: their result stands (a stop stays a stop)
      next = { ...next, look: before, lookOf: cur.lookOf, lookBy: cur.lookBy, lookAt: cur.lookAt, lookLine: cur.lookLine, lookSha: cur.lookSha, lookAskedBy: cur.lookAskedBy, lookAskedAt: cur.lookAskedAt };
    else if (before === "agreed" || before === "change" || before === "stopped" || before === "stale")
      next = { ...next, look: "stale", lookOf: cur.lookOf, lookBy: cur.lookBy, lookAt: cur.lookAt, lookLine: cur.lookLine, lookSha: cur.lookSha, lookAskedBy: cur.lookAskedBy, lookAskedAt: cur.lookAskedAt };
    let line = `Letter signed off by ${who}, ${at.slice(0, 10)} · fingerprint ${s.slice(0, 8)}`;
    if (next.look === "stale") line += ` · changed after ${next.lookBy}'s second look; needs a new look`;
    return [clean(next), e("signoff", s, line)];
  }
  if (body.action === "change") {
    if (cur.state !== "signed") throw new Error(cur.state === "sent" ? "only a signed letter that is not sent yet can be changed" : "this letter is still a draft; edit it on the page");
    const keep: LookFields = cur.look && cur.look !== "waived"
      ? { look: cur.look, lookOf: cur.lookOf, lookAskedBy: cur.lookAskedBy, lookAskedAt: cur.lookAskedAt, lookBy: cur.lookBy, lookAt: cur.lookAt, lookLine: cur.lookLine, lookSha: cur.lookSha } : {};
    return [clean({ state: "draft" as const, ...keep }), e("change", cur.sha ?? "", `Letter opened for a change by ${who}, ${at.slice(0, 10)}; the sign-off is cleared`)];
  }
  if (body.action === "sent") {
    if (cur.state !== "signed") throw new Error(cur.state === "draft" ? "sign off the letter before marking it sent" : "this letter is already marked sent");
    const why = lookWaiting(cur);
    if (why) throw new Error(why);
    const due = dueFrom(at);
    return [{ ...cur, state: "sent", sentBy: who, sentAt: at, due }, e("sent", cur.sha ?? "", `Letter marked sent by ${who}, ${at.slice(0, 10)} · answer by ${due}`, { due })];
  }
  if (body.action === "ask" || body.action === "look" || body.action === "nolook") {
    if (cur.state !== "signed") throw new Error(cur.state === "draft" ? "sign off the letter first" : "this letter is already marked sent");
    const lk = cur.look ?? "none";
    const sha = cur.sha ?? "";
    if (body.action === "ask") {
      const of = words(body.reviewer, OFFICER_MAX);
      if (!of) throw new Error("type the name of the colleague who will look");
      if (samePerson(of, cur.signedBy)) throw new Error(`${of} signed off this letter. A second look needs someone else`);
      if (lk === "agreed") throw new Error("this letter has had its second look");
      if (lk === "change" || lk === "stopped") throw new Error("change the letter first; then ask for a new look");
      const { noLook: _n, noLookBy: _nb, noLookAt: _na, lookBy: _b, lookAt: _a, lookLine: _l, lookSha: _s, ...rest } = cur;
      const why = cur.lookRule ? `rule: rests on the signer's own ${cur.lookRuleKind}` : "asked without the rule";
      return [clean({ ...rest, look: "asked" as const, lookOf: of, lookAskedBy: who, lookAskedAt: at }),
              e("ask", sha, `Second look asked of ${of} by ${who}, ${at.slice(0, 10)} · ${why}`, { reviewer: of })];
    }
    if (body.action === "look") {
      const by = words(body.reviewer, OFFICER_MAX);
      const res = body.result;
      const line = words(body.line, LINE_MAX);
      if (lk !== "asked") throw new Error("no second look is asked for on this letter");
      if (!by) throw new Error("type your own name");
      if (samePerson(by, cur.signedBy)) throw new Error(`${by} signed off this letter. A second look needs someone else`);
      if (res !== "agree" && res !== "change" && res !== "stop") throw new Error("result must be agree, change or stop");
      if (res !== "agree" && !line) throw new Error(res === "change" ? "write one line on what should change" : "write one line on why the letter should stop");
      const look = ({ agree: "agreed", change: "change", stop: "stopped" } as const)[res];
      const said = res === "agree" ? `agreed · fingerprint ${sha.slice(0, 8)}` : res === "change" ? `change asked: "${line}"` : `stopped: "${line}"`;
      return [clean({ ...cur, look, lookBy: by, lookAt: at, lookLine: res === "agree" ? undefined : line, lookSha: sha }),
              { ...e("look", sha, `Second look by ${by}, ${at.slice(0, 10)}: ${said}`, { result: res, ...(res !== "agree" ? { reason: line } : {}) }), officer: by }];
    }
    const reason = words(body.reason, LINE_MAX);
    if (lk === "stopped") throw new Error("a stopped letter is passed only by changing it");
    if (lk === "change") throw new Error("change the letter first");
    if (lk === "agreed") throw new Error("this letter has had its second look");
    if (!reason) throw new Error("write one line on why no one else can look");
    const { lookOf: _o, lookAskedBy: _ab, lookAskedAt: _aa, ...rest } = cur;
    return [clean({ ...rest, look: "waived" as const, noLook: reason, noLookBy: who, noLookAt: at }),
            e("nolook", sha, `${lk === "stale" ? "No new look" : "No second look"}: "${reason}" · ${who}, ${at.slice(0, 10)}`, { reason })];
  }
  throw new Error("action must be signoff, change, sent, ask, look or nolook");
}

/** The second look as the seal says it (tracelink/letter.py look_words). */
export function lookWords(st: LetterState): string {
  const lk = st.look ?? "none";
  if (lk === "agreed") return `second look by ${st.lookBy}, ${String(st.lookAt).slice(0, 10)}, agreed`;
  if (lk === "waived") return `no second look: "${st.noLook}"`;
  if (lk === "asked") return `second look asked of ${st.lookOf}, not given`;
  if (lk === "change" || lk === "stopped")
    return `second look by ${st.lookBy}, ${String(st.lookAt).slice(0, 10)}, ${lk === "change" ? "asked for a change" : "stopped the letter"}: "${st.lookLine}"`;
  if (lk === "stale") return `changed after ${st.lookBy}'s second look, no new look`;
  if (st.lookRule) return `a second look was asked for (rests on the signer's own ${st.lookRuleKind}), not given`;
  return "no second look asked for";
}

/** What the seal says about the letter (tracelink/letter.py seal_part). */
export function sealPart(st: LetterState | null | undefined): (LetterState & { line: string }) | null {
  if (!st || st.state === "draft") return null;
  let line = `Letter: signed off by ${st.signedBy}; ${lookWords(st)}`;
  if (st.state === "sent") line += `; sent ${String(st.sentAt).slice(0, 10)}, answer by ${st.due}`;
  const look = Object.fromEntries(LOOK_KEYS.filter((k) => st[k] !== undefined && st[k] !== null && st[k] !== "").map((k) => [k, st[k]]));
  return { state: st.state, text: st.text, sha: st.sha, signedBy: st.signedBy, signedAt: st.signedAt, ...(st.state === "sent" ? { sentAt: st.sentAt, due: st.due } : {}), line,
           ...(Object.keys(look).length ? { look } : {}) } as LetterState & { line: string };
}
