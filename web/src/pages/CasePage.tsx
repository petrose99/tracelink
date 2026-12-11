import { GroupIds } from "../groupIds";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { LANES, LEVERS, REL_ORDER, REL_READS, type RelId } from "../checks";
import { RepoLink } from "../footer";
import { Arrows, LeverBadge, Term, jumpToCard } from "../components";
import { FIRM_REF, loadCase, type CaseFile, type Hit, type HitCypher, type Meta, type ProofRef, type RelCheck } from "../data";
import { REL_STATUS, relNamesOf } from "./Worklist";
import { cell, moneyShort } from "../format";
import { GraphSection } from "./GraphSection";
import { GroupDrawingPanel, RelationshipsPanel } from "./Relationships";
import { BriefPanel } from "./BriefPanel";
import { RoleNote } from "../roleSwitch";
import { useRole, type Role } from "../staff";
import { openRoute, routeHref } from "../routeLink";
import { BriefMap } from "./BriefMap";
import { CaseCopyCard } from "./CaseCopyCard";
import { GuessesCard } from "./GuessesCard";
import { JudgedCard } from "./JudgedCard";
import { ExplanationsCard } from "./ExplanationsCard";
import { ClaimPointCtx, useClaimPoint, useClaimPointState } from "../claimPoint";
import { caseLetter } from "../data";
import type { LetterState } from "../letterStage";
import { LetterStage } from "./LetterStage";
import { linkLines, recordName } from "../linkLines";
import { graphHref } from "../caseKey";
import { CaseClosedCtx, useCaseClosed, useCaseClosedState } from "../caseClosed";
import { ClosedLine, CloseCase, SecondReviewLine, useRecheck } from "./CloseCase";
import { PartCtx, andWords, copyFires, usePart, usePartState } from "../parts";
import { DecideWaits, FirstLook, HandOver, NewLookWaits, PartStrip, PrepareBriefNote, PreparedLine } from "./CaseParts";

type Names = Partial<Record<RelId, string>>;
const nameOf = (id: RelId, rel: Names) => rel[id] ?? "Relationship check";

/** Check cards in order, R1 to R9. */
export function orderHits(hits: Hit[]): Hit[] {
  return [...hits].sort((a, b) => REL_ORDER.indexOf(a.id) - REL_ORDER.indexOf(b.id));
}

export function CasePage({ refId, meta, query }: { refId: string; meta: Meta; query?: URLSearchParams }) {
  const relNames = relNamesOf(meta);
  const [c, setC] = useState<CaseFile | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const cp = useClaimPointState(refId);
  const closedFirm = c ? (c.kind === "group" ? c.addressee ?? c.members?.[0]?.ref ?? c.ref : c.ref) : "";
  const closing = useCaseClosedState(closedFirm);
  // Step pd1: the part the case is in (Prepare or Decide) and the part on screen (`?part=`).
  const pc = usePartState(closedFirm, query?.get("part") ?? null);
  const role = useRole();
  useEffect(() => {
    setC(null);
    setErr(null);
    loadCase(refId).then(setC, () => setErr(refId));
  }, [refId]);

  // The fired checks' proof records: their links lead the table under the drawing (4zq).
  const proof = useMemo(() => new Set((c?.hits ?? []).flatMap((h) => h.refs.map((r) => r.rec).filter((x): x is string => !!x))), [c]);
  if (err)
    return (
      <div className="card stack-sm" role="alert">
        <h1>Case {err} was not found</h1>
        <p><a href="#/">Back to the worklist</a></p>
      </div>
    );
  if (!c) return <p className="muted" role="status">Loading case {refId}…</p>;

  const isGroup = c.kind === "group";
  const nMembers = (c.members ?? []).length;
  const ordered = orderHits(c.hits);
  const fires = copyFires(pc.st);
  // A check that fires on the copy only through an accepted link is not "no flag" (pd1 part 3).
  const noFlag = REL_ORDER.filter((id) => meta.relChecks?.[id] && !c.hits.some((h) => h.id === id) && !fires.includes(id));
  const briefFirm = isGroup ? c.addressee ?? c.members?.[0]?.ref ?? c.ref : c.ref;
  // Which part's view: none on a copy without parts (made before pd1, the static site) or a sealed case.
  const parted = !!pc.st?.part && !closing.sealed;
  const prep = parted && pc.view === "prepare";
  const dec = parted && pc.view === "decide";
  const inPart = (p: "prepare" | "decide") => parted && pc.st!.part === p && pc.view === p;
  const lookDone = !!pc.st?.firstLook;
  // Step ro1: Prepare is the analyst's, Decide the officer's. The other person sees the part read-only: its content
  // stays, its actions wait (a disabled fieldset), and one line under the strip says whose part it is.
  const analyst = role === "analyst";
  const lockFor = (owner: Role, node: ReactNode) => (role === owner ? node
    : <fieldset className="role-lock" disabled aria-describedby="role-note">{node}</fieldset>);
  const checkNames = ordered.map((h) => h.id).join(", ");
  // pd1 §4: in Decide, "Judged before hand-over" comes first, before anything built on those judgments.
  const brief = (
    <div className="case-brief">
      {inPart("decide") && lockFor("officer", <JudgedCard firm={briefFirm} caseRef={c.ref} />)}
      <BriefPanel firm={briefFirm} forGroup={isGroup} locked={role !== "officer" && !closing.sealed} />
    </div>
  );
  const rail = (
    <aside className="rail" aria-label={prep ? "Hand over and case file" : analyst ? "Case file" : "Next step and decision"}>
      <SecondReviewLine />
      <ClosedLine />
      {prep && lockFor("analyst", <HandOver caseRef={c.ref} />)}
      {prep && pc.st!.part !== "prepare" && <PreparedLine />}
      {dec && lockFor("officer", <DecideWaits />)}
      {inPart("decide") && lockFor("officer", <NewLookWaits />)}
      {/* The officer's own steps are not shown to the analyst at all: the note under the case head says whose they are. */}
      {!analyst && inPart("decide") && lockFor("officer", <FirstLook hits={c.hits} firm={briefFirm} checkNames={checkNames} />)}
      {/* sh1 §4.2: a closed case shows "Case closed" in Next step's place. pd1: Next step waits for the first look. */}
      {!analyst && !closing.sealed && pc.loaded && (!parted || (inPart("decide") && lookDone)) && lockFor("officer", <NextStep c={c} firm={briefFirm} />)}
      <BriefMap firm={briefFirm} />
      <CaseCopyCard firm={briefFirm} names={relNames} />
    </aside>
  );

  return (
    <ClaimPointCtx.Provider value={cp}>
    <CaseClosedCtx.Provider value={closing}>
    <PartCtx.Provider value={pc}>
    <div className="stack">
      <nav aria-label="Breadcrumb" className="small">
        <a href="#/">Worklist</a> <span className="muted" aria-hidden="true">/</span> <span aria-current="page">{isGroup ? c.ref.split("+").join(" + ") : c.ref}</span>
      </nav>
      <div className="case-head">
        {c.demo === "ordinary" && <div className="row"><span className="badge outline">An ordinary firm</span></div>}
        {c.demo === "linkage" && <div className="row"><span className="badge outline" style={{ whiteSpace: "normal" }}>{fires.length
          ? `Two register entries judged one person · ${andWords(fires)} fires on the copy`
          : "No check fired: two register entries may be one person"}</span></div>}
        {isGroup ? (
          <h1>
            Group case <span className="muted" style={{ fontWeight: 400 }}>·</span> {nMembers === 1 ? "1 firm" : `${nMembers} firms`}
            <span className="sr-only"> {c.ref.split("+").join(" + ")}</span>
          </h1>
        ) : (
          <h1>
            <span className="mono" style={{ fontSize: "inherit", fontWeight: 500 }}>{c.ref}</span> <span className="muted" style={{ fontWeight: 400 }}>·</span>{" "}
            {c.name && <>{c.name} <span className="muted" style={{ fontWeight: 400 }}>·</span>{" "}</>}
            <span style={{ fontWeight: 400 }}>{c.sector === "Not recorded" ? "sector not recorded" : c.sector}</span>
          </h1>
        )}
        {isGroup ? (
          <>
            <p className="lede">
              {ordered.length === 1 ? "A relationship check links" : `${ordered.length} relationship checks link`} {nMembers === 1 ? "this firm with a party outside the register" : "these firms"}. One information request goes to{" "}
              <span className="mono">{c.addressee}</span>{nMembers > 2 ? "; the others are not contacted for it" : nMembers === 2 ? "; the other firm is not contacted for it" : ""}. A flag is a question, not a finding.
            </p>
            <ul className="plain stack-sm" aria-label="What to ask">
              {ordered.map((h) => meta.relChecks?.[h.id]?.asks && (
                <li key={h.id}><span className="mono">{h.id}</span> {meta.relChecks[h.id]!.asks}</li>
              ))}
            </ul>
          </>
        ) : (
          <p className="lede">
            {ordered.length === 0 && fires.length
              ? `No relationship check fired on the office's records when the worklist ran. With a link accepted in Prepare, ${andWords(fires)} fires on this case's copy.`
              : ordered.length === 0
              ? "No relationship check fired on this firm, and no other firm shares a director, address or account with it."
              : `${ordered.length === 1 ? "One relationship check" : `${ordered.length} relationship checks`} fired: a question about this firm's links with others, with no money counted as tax.`}{" "}
            A flag is a question, not a finding.
          </p>
        )}
        <LaneLine c={c} />
        <PartStrip caseRef={c.ref} />
        {!closing.sealed && (parted
          ? pc.st!.part === pc.view && <RoleNote id="role-note" needed={pc.view === "prepare" ? "analyst" : "officer"}
              doing={pc.view === "prepare" ? "judge the links and hand the case over" : "decide the case"} />
          : pc.loaded && analyst && <RoleNote id="role-note" needed="officer" doing="brief, write the letter and close the case" />)}
      </div>
      <div className="case-grid">
        <CaseBand c={c} ordered={ordered} relNames={relNames} />
        {/* 4zq: the brief right under "Why this case", before the drawing; on phones it comes before Next step too.
            pd1 §3/§7: Prepare has no brief; the suggestions take its place and Hand over follows them on phones.
            In Decide the first question comes right after "Why this case" on phones, before the brief. */}
        {prep ? <div className="case-brief case-sugg"><GuessesCard firm={briefFirm} judging={inPart("prepare") && analyst} /></div> : dec ? rail : brief}
        {prep || dec ? (dec ? brief : rail) : rail}
        <div className="stack case-main">
          {isGroup && nMembers > 1 && <GroupDrawingPanel groupKey={c.ref} proof={proof} />}
          {!isGroup && <RelationshipsPanel refId={c.ref} proof={proof} />}
          {isGroup && <MembersCard c={c} />}
          {/* pd1 §4: in Decide the suggestions sit in "Judged before hand-over" (signed, and folded "Not yet judged"). */}
          {!prep && !inPart("decide") && <GuessesCard firm={briefFirm} judging={(!parted || inPart("prepare")) && analyst} />}
          {!prep && <ExplanationsCard firm={briefFirm} />}
          {ordered.length > 0 && <h2>Checks that fired</h2>}
          {ordered.map((h) => (
            <RelHitCard key={h.id} h={h} name={nameOf(h.id, relNames)} rc={meta.relChecks?.[h.id]} caseRef={c.ref} />
          ))}
          {!isGroup && noFlag.length > 0 && (
            <section className="card stack-sm" aria-labelledby="nf-h">
              <h2 id="nf-h">Checks with no flag</h2>
              <details className="fold">
                <summary>{noFlag.length === 1 ? "1 check ran on this firm's records and asked nothing" : `${noFlag.length} checks ran on this firm's records and asked nothing`}</summary>
                <ul className="small no-flag-list">
                  {noFlag.map((id) => (
                    <li key={id}><span className="mono">{id}</span> <strong>{nameOf(id, relNames)}</strong>{meta.relChecks?.[id]?.asks ? <>: {meta.relChecks[id]!.asks}</> : null}</li>
                  ))}
                </ul>
              </details>
            </section>
          )}
          {!isGroup && <GraphSection c={c} />}
          {prep && <PrepareBriefNote />}
        </div>
      </div>
    </div>
    </PartCtx.Provider>
    </CaseClosedCtx.Provider>
    </ClaimPointCtx.Provider>
  );
}

/** A fired relationship check: what it asks, what the records show, and the records themselves. */
function RelHitCard({ h, name, rc, caseRef }: { h: Hit; name: string; rc?: RelCheck; caseRef: string }) {
  return (
    <article className="card hit" id={`card-${h.id}`} tabIndex={-1} aria-labelledby={`hit-${h.id}`}>
      <div className="hit-head">
        <div className="stack-sm" style={{ gap: 4 }}>
          <span className="small muted">
            <Term t="Relationship check">Relationship check</Term> · no money counted as tax
          </span>
          <h3 id={`hit-${h.id}`}><span className="mono">{h.id}</span> {name}</h3>
        </div>
        <HitBadge />
      </div>
      <GoneLine check={h.id} />
      {rc?.asks && <p>{rc.asks}</p>}
      <dl className="kv">
        <dt>What the records show</dt>
        <dd><Arrows text={h.calc ?? h.detail ?? ""} /></dd>
        {rc?.ruleOut?.length ? (<><dt>Rule out first</dt><dd>{rc.ruleOut.join("; ")}</dd></>) : null}
      </dl>
      <HowCheckWorks id={h.id} rc={rc} />
      <ProofTable h={h} />
      {h.cypher && <ShowCypher id={h.id} cy={h.cypher} caseRef={caseRef} />}
    </article>
  );
}

/** The hit card's badge: an open question, or on a closed case what became of it (sh1 §4.2). */
function HitBadge() {
  const shut = useCaseClosed();
  if (!shut?.sealed || !shut.closed) return <span className="badge amber"><span className="dot" aria-hidden="true" />Open question</span>;
  return <span className="badge outline">{shut.closed.outcome === "request-sent" ? "Asked · case closed" : "Case closed"}</span>;
}

/** On a closed case whose re-check found this check's finding gone, one line says so (sh1 §4.2). */
function GoneLine({ check }: { check: string }) {
  const again = useRecheck();
  if (!again || again.holds) return null;
  const gone = (again.differences ?? []).some((d) => d.what === "gone" && d.check === check);
  if (!gone) return null;
  const on = (again.changes ?? []).find((a) => a.cause)?.on ?? again.at;
  const when = new Date(on).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });
  return (
    <p className="small gone-line">
      Gone after an amendment on {when}: see <a href="#closed-h" onClick={(e) => { e.preventDefault(); document.getElementById("closed-h")?.scrollIntoView({ block: "start" }); }}>Case closed</a>.
    </p>
  );
}

/** "How this check works" (sh1 §4.4, in place of the Checks page): what the check reads, how often it fired in this
 * world, its query file, and where to read what a flag does not tell you. */
function HowCheckWorks({ id, rc }: { id: RelId; rc?: RelCheck }) {
  return (
    <details className="hit-more">
      <summary>How this check works</summary>
      <dl className="kv">
        <dt>Reads</dt>
        <dd>{REL_READS[id]}</dd>
        <dt>In this world</dt>
        <dd>
          {rc?.groups
            ? <>Fired on {rc.filers} {rc.filers === 1 ? "firm" : "firms"} in {rc.groups} {rc.groups === 1 ? "case" : "cases"}. <a href={`#/?check=${id}`}>List them</a></>
            : "Ran and found no link."}
        </dd>
        <dt>The query</dt>
        <dd><span className="mono">checks/{id}.cypher</span></dd>
      </dl>
      <p className="small">A flag is a question, not a finding: <RepoLink path="docs/LIMITS.md">what a flag does not tell you</RepoLink></p>
    </details>
  );
}

/** "Show the Cypher": the Relate query behind this finding, as the check file holds it, with its params; and a link
 * that opens the Graph page with the same query narrowed to this finding in the Cypher box, ready to run. */
function ShowCypher({ id, cy, caseRef }: { id: string; cy: HitCypher; caseRef: string }) {
  const params = Object.entries(cy.params)
    .map(([k, v]) => "$" + k + " = " + (typeof v === "string" ? `'${v}'` : v.toLocaleString("en"))).join(" · ");
  const href = graphHref(caseRef, id);
  return (
    <details className="hit-more">
      <summary>Show the Cypher</summary>
      <div className="stack-sm">
        <p className="small">
          This finding is one row of <span className="mono">{cy.file}</span>, run on the office store with {params}.
        </p>
        <pre className="rel-cypher-code" tabIndex={0} aria-label={`Cypher of ${id}`}>{cy.text}</pre>
        <p className="small row">
          <a className="btn" href={href}>Run it in the Cypher box</a>
          <span className="muted">The same query with the values written in, narrowed to this finding.</span>
        </p>
      </div>
    </details>
  );
}

/** A group case's members: who is asked, and each one's own case. */
function MembersCard({ c }: { c: CaseFile }) {
  const ms = c.members ?? [];
  return (
    <section className="card stack-sm" aria-labelledby="members-h">
      <h2 id="members-h">Firms in this <Term t="Group case">group case</Term></h2>
      <ul className="plain">
        {ms.map((m) => (
          <li key={m.ref}>
            <a className="mono" href={`#/case/${m.ref}`}>{m.ref}</a>
            <span className="muted">
              {" · "}{m.amount ? `${moneyShort(m.amount)} on the pattern` : "no amount on the pattern"}
              {m.addressee ? " · the one asked" : " · not contacted for this case"}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}

const OWN_UNIT = "A relationship check found a pattern involving this firm. One information request goes to this firm, and no money is counted as tax.";

function LaneLine({ c }: { c: CaseFile }) {
  const ownUnit = c.kind !== "group" && c.lane === "group" && c.addressee === c.ref;
  const groups = c.kind === "group" ? [] : c.groups ?? [];
  if (!c.lane && !groups.length) return null;
  return (
    <div className="stack-sm" style={{ gap: 4 }}>
      {c.lane && c.kind !== "group" && (
        <p className="lane-line small"><span className="badge outline">{ownUnit ? "One firm" : LANES[c.lane].label}</span><span>{ownUnit ? OWN_UNIT : LANES[c.lane].what}</span></p>
      )}
      {groups.length > 0 && (
        <p className="small">
          {groups.length === 1 ? "Its group case: " : "Its group cases: "}
          {groups.map((g, i) => <span key={g}>{i > 0 && ", "}<a className="mono" href={`#/case/${g}`}><GroupIds ids={g.split("+")} /></a></span>)}
        </p>
      )}
    </div>
  );
}

/** Proof: the records of the world (kind and id) that the check cites. */
function ProofTable({ h }: { h: { id: string; refs: ProofRef[]; refsTotal: number } }) {
  const [all, setAll] = useState(false);
  const shown = all ? h.refs : h.refs.slice(0, 4);
  if (!h.refs.length) return <p className="small muted">Absence is the finding: the records this check needs hold nothing for the firm.</p>;
  return (
    <div className="stack-sm">
      <h4><Term t="Cited record">Cited records</Term> in the graph</h4>
      <div className="table-wrap proof" tabIndex={0} role="region" aria-label={`Cited records for ${h.id}`}>
        <table>
          <caption className="sr-only">Cited records for {h.id}: source, record, date, and each value</caption>
          <thead>
            <tr>
              <th scope="col">Source</th>
              <th scope="col">Record</th>
              <th scope="col">Date</th>
              <th scope="col">Values</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((r, i) => {
              const sys = r.c.find(([col]) => col === "system")?.[2];
              const rest = r.c.filter(([col]) => col !== "system");
              return (
                <tr key={`${r.rec}${i}`}>
                  <td data-label="Source">{typeof sys === "string" ? sys : r.s}</td>
                  <td data-label="Record">
                    <span className="small">{r.s}</span>
                    <br />
                    {r.rec ? <OpenRecord r={r} sys={typeof sys === "string" ? sys : r.s} /> : <span className="mono">{recordName(r)}</span>}
                  </td>
                  <td className="nowrap" data-label="Date">{r.p ?? "–"}</td>
                  <td data-label="Values">
                    <span className="cells">
                      {rest.map(([col, , v]) => (
                        <span key={col} className="cellv">
                          <span className="mono">{col}</span>{" "}
                          {col === "party" && typeof v === "string" && FIRM_REF.test(v) ? <a className="mono" href={`#/case/${v}`}>{v}</a> : col === "amount" && typeof v === "number" ? `${cell(v, col)} XTS` : cell(v, col)}
                        </span>
                      ))}
                    </span>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <div className="row" style={{ justifyContent: "space-between" }}>
        <span className="note-line">Showing {shown.length} of {h.refsTotal} records.</span>
        {h.refs.length > 4 && (
          <button type="button" className="btn ghost" onClick={() => setAll(!all)} aria-expanded={all}>
            {all ? "Show fewer records" : `Show all ${h.refs.length} records`}
          </button>
        )}
      </div>
    </div>
  );
}

/** A cited record's name opens its details (pd1 §11.4: "Is there a risk to address?" waits until a record of the
 * hit has been opened). */
function OpenRecord({ r, sys }: { r: ProofRef; sys: string }) {
  const pc = usePart();
  const [open, setOpen] = useState(false);
  const seen = !!r.rec && !!pc?.seen.includes(r.rec);
  return (
    <span className="open-record">
      <button type="button" className="rec-open mono" aria-expanded={open} title={r.rec}
        onClick={() => { setOpen(!open); if (r.rec) pc?.markSeen(r.rec); }}>
        {recordName(r)}{seen && <span className="sr-only"> (opened)</span>}
      </button>
      {open && (
        <span className="rec-detail small">
          {r.s} from {sys}{r.p ? `, ${r.p}` : ""}. Graph id <span className="mono">{r.rec}</span>.
        </span>
      )}
    </span>
  );
}

/** One line in words with firm references as links to their cases. */
function LinkText({ text, me }: { text: string; me: string }) {
  const parts = text.split(/(NV-T-\d+)/);
  return <>{parts.map((x, i) => (/^NV-T-\d+$/.test(x) && !me.split("+").includes(x) ? <a key={i} className="mono" href={`#/case/${x}`}>{x}</a> : /^NV-T-\d+$/.test(x) ? <span key={i} className="mono">{x}</span> : <span key={i}>{x}</span>))}</>;
}

function WhyLinked({ h, me, names = {} }: { h: Hit; me: string; names?: Record<string, string> }) {
  const lines = linkLines(h.refs, names);
  if (!lines.length) return null;
  return (
    <div className="band-top why-linked">
      <h3 className="h-small" id="linked-h">Why these firms are linked</h3>
      <ul className="why-linked-list" aria-labelledby="linked-h">
        {lines.map((l) => {
          // A register entry on this firm itself is already the whole route (holder → this firm): no link to a one-step route.
          const own = l.key.startsWith("reg:") && l.parties[0] === me;
          const from = me.includes("+") || own ? undefined : l.parties.find((x) => x && x !== me);
          return (
          <li key={l.key}>
            <span><LinkText text={l.text} me={me} /></span>
            <span className="why-linked-recs small muted">
              {l.recs.length <= 3 ? l.recs.join(", ") : `${l.recs.slice(0, 2).join(", ")} +${l.recs.length - 2} more`}
            </span>
            {from && <a className="why-linked-route small" href={routeHref(me, from)} onClick={(e) => openRoute(e, me, from)}
              aria-label={`See the route from ${names[from] ?? from} to this case on the drawing`}>See the route ›</a>}
          </li>
          );
        })}
      </ul>
      {h.refsTotal > h.refs.length && <p className="note-line">From the first {h.refs.length} of {h.refsTotal} records; all are listed under the check below.</p>}
    </div>
  );
}

function CaseBand({ c, ordered, relNames }: { c: CaseFile; ordered: Hit[]; relNames: Names }) {
  const lead = ordered.find((h) => h.id === c.top) ?? ordered[0];
  const lines = lead ? ordered.filter((h) => h !== lead).slice(0, 2) : [];
  const go = jumpToCard;
  const jump = (h: Hit) => (
    <a href={`#/case/${c.ref}`} onClick={(e) => go(e, h.id)}>
      <span className="mono">{h.id}</span> {nameOf(h.id, relNames)}
    </a>
  );
  const shut = useCaseClosed();
  const part = usePart()?.st;
  const usePartView = usePart()?.view;
  // pd1: an open case with parts says where it stands in them, not the worklist's slot.
  const partStatus = part?.part && part.copy === "open" ? (part.part === "prepare" ? "Preparing" : part.firstLook ? "Deciding: risk to address" : "Ready to decide") : null;
  const status = shut?.sealed && shut.closed ? `Closed · ${shut.closed.outcomeLabel}` : partStatus ? partStatus : c.relStatus ? REL_STATUS[c.relStatus] ?? c.relStatus : c.lever === "no_action" ? "Nothing to ask" : c.kind !== "group" && c.lane === "group" ? "Through its group case" : "–";
  return (
    <section className="card case-band" aria-labelledby="why-h">
      <div className="band-top">
        <h2 id="why-h" className="h-small">Why this case</h2>
        {!lead ? (
          part?.judged?.some((j) => j.adds) ? (
            <p className="small">
              No check fired on the office's records when the worklist ran. A link accepted in Prepare makes{" "}
              {copyFires(part).length ? andWords(copyFires(part)) : "a check"} fire on
              this case's copy: see {usePartView === "decide" ? "“Judged before hand-over”" : "“Links the register may be missing”"}.
            </p>
          ) : <p className="small">No check fired. No action.</p>
        ) : (
          <p className="band-main">
            <strong className="main-tag">Main finding · </strong>
            {jump(lead)}
          </p>
        )}
      </div>
      {lead && <WhyLinked h={lead} me={c.ref} names={c.names} />}
      <div className="facts">
        <div className="fact"><span className="k">Place in the queue</span><span className="v">{c.relPos ? c.relPos : c.kind !== "group" && c.lane === "group" ? "Through its group case" : "Not on the worklist"}</span></div>
        {!(c.kind !== "group" && c.lane === "group" && !c.relPos) && <div className="fact"><span className="k">Status</span><span className="v">{status}</span></div>}
      </div>
      {lines.length > 0 && (
        <div className="band-top">
          <ol className="why-lines">
            {lines.map((h) => <li key={h.id}>{jump(h)}</li>)}
          </ol>
          {ordered.length > 3 && <p className="note-line">{ordered.length - 3} more below, in the same order.</p>}
        </div>
      )}
    </section>
  );
}

/** "Read the case brief first" (4zq): a nudge, not a lock. Takes the officer to the brief and its Brief me button. */
function toBrief(e: React.MouseEvent) {
  e.preventDefault();
  const card = document.getElementById("brief-h")?.closest("section");
  card?.scrollIntoView({ behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start" });
  (document.getElementById("brief-me") as HTMLElement | null)?.focus({ preventScroll: true });
}

function NextStep({ c, firm }: { c: CaseFile; firm: string }) {
  const cp = useClaimPoint();
  const pc = usePart();
  const briefed = cp?.briefed ?? null;
  const hasLetter = !(c.kind !== "group" && c.lane === "group" && c.addressee == null) && c.lever !== "no_action" && c.hits.length > 0;
  // A firm a check fired on has a letter on its case copy, even when it is drafted on its group case's page.
  const fired = c.hits.length > 0;
  const nothing = c.lever === "no_action";
  const shut = useCaseClosed();
  const closedNow = !!shut?.sealed;
  const [letter, setLetter] = useState<LetterState | null>(null);
  useEffect(() => {
    let live = true;
    setLetter(null);
    if (fired) caseLetter(firm).then((r) => { if (live && r.ok) setLetter(r.data); });
    return () => { live = false; };
  }, [firm, fired, closedNow]);
  return (
    <section className="card stack-sm next-step" aria-labelledby="next-h">
      <h2 id="next-h" style={{ fontSize: 20 }}>Next step</h2>
      <div className="row" title={`Why: ${c.why.replace(/\.$/, "")}.`}><LeverBadge lever={c.lever} /></div>
      <p className="small">{LEVERS[c.lever].what}</p>
      {!hasLetter && c.lane === "group" && c.kind !== "group" && (
        <p className="small">
          The request goes out through {(c.groups ?? []).length === 1 ? "the group case" : "the group cases"}{" "}
          {(c.groups ?? []).map((g, i) => <span key={g}>{i ? ", " : ""}<a className="mono" href={`#/case/${g}`}><GroupIds ids={g.split("+")} /></a></span>)}, to the member named there.
        </p>
      )}
      {hasLetter && <LetterStage c={c} firm={firm} briefed={briefed} letter={letter} setLetter={setLetter} sealed={closedNow} toBrief={toBrief} />}
      <CloseCase firm={firm} needsBrief={c.hits.length > 0} briefed={!!briefed} letter={fired ? letter ?? { state: "draft" } : null} letterHere={hasLetter} toBrief={toBrief} seen={pc?.seen} />
      <p className="note-line">
        {nothing ? "No check fired on this firm; close it when you have looked." : "No check or score closes a case; the officer decides."}
      </p>
    </section>
  );
}
