// Accessibility and page check against a running server (python server.py) or the static site (tracelink/site.py): opens the worklist, the graph page and every case page at 1440 and 390 px; reports console errors, page errors, failed requests, axe
// violations and horizontal scroll, and saves screenshots of the main screens.
//   node scripts/axe-shots.mjs [base URL, default http://127.0.0.1:8000] [screenshot folder, default /tmp/tracelink-shots]
import { createRequire } from "node:module";
import { readFileSync, existsSync, mkdirSync } from "node:fs";
const req = createRequire(new URL("../package.json", import.meta.url));
const { chromium } = req("playwright-core");
const axeSrc = readFileSync(req.resolve("axe-core/axe.min.js"), "utf8");
const base = process.argv[2] ?? "http://127.0.0.1:8000";
const shots = process.argv[3] ?? "/tmp/tracelink-shots";
mkdirSync(shots, { recursive: true });
const exe = [
  `${process.env.HOME}/.cache/ms-playwright/chromium_headless_shell-1248/chrome-headless-shell-linux64/chrome-headless-shell`,
  `${process.env.HOME}/.cache/ms-playwright/chromium-1248/chrome-linux64/chrome`,
].find(existsSync);
const wl = await (await fetch(`${base}/data/worklist.json`)).json();
// The static site (python -m tracelink.site) runs Relate in the page: Cypher answers come from a worker, not /api.
const isStatic = (await (await fetch(`${base}/`)).text()).includes('name="tracelink-site"');
const meta = await (await fetch(`${base}/data/meta.json`)).json();
const refs = new Set(wl.map((r) => r.ref));
for (const r of wl) for (const m of r.members ?? []) refs.add(m);
if (meta.demo.ordinary) refs.add(meta.demo.ordinary);
if (meta.demo.linkage) refs.add(meta.demo.linkage);
const screens = [["worklist", "#/"], ["worklist-r4", "#/?check=R4"], ["graph", "#/graph"], ["graph-starter", "#/graph?q=money-sent-abroad"], ["graph-finding", "#/graph?from=NV-T-047&case=NV-T-047%2BNV-T-048&check=R4"], ["graph-group", "#/graph?case=NV-T-043+NV-T-044&check=R3"], ...[...refs].map((r) => [r, `#/case/${r}`])];
// ro1: pick who is working, as the header switch does (local storage + the page's event).
const workAs = async (page, role) => {
  await page.evaluate((r) => { localStorage.setItem("tracelink.workingAs", r); window.dispatchEvent(new CustomEvent("tracelink-role")); }, role);
  await page.waitForTimeout(300);
};
const browser = await chromium.launch({ executablePath: exe, args: ["--disable-gpu", "--no-sandbox"] });
let bad = 0;
for (const width of [1440, 390]) {
  const ctx = await browser.newContext({ viewport: { width, height: width > 500 ? 900 : 844 } });
  const page = await ctx.newPage();
  const errs = [];
  // 4p: the app asks for nothing it does not serve, so any 4xx/5xx or console error is a problem. Headless WebGL driver
  // notes are noise from the test browser, not the page.
  page.on("console", (m) => { if ((m.type() === "error" || m.type() === "warning") && !/GL Driver Message/.test(m.text())) errs.push(`${m.type()}: ${m.text()}`); });
  page.on("pageerror", (e) => errs.push(`pageerror: ${e.message}`));
  page.on("requestfailed", (r) => errs.push(`requestfailed: ${r.url()}`));
  page.on("response", (r) => { if (r.status() >= 400) errs.push(`http ${r.status()}: ${r.url()}`); });
  for (const [name, hash] of screens) {
    errs.length = 0;
    await page.goto(`${base}/${hash}`);
    await page.waitForSelector("main h1", { timeout: 15000 });
    await page.waitForTimeout(1500);
    // ro1: work each case as the person whose part it is in (the analyst in Prepare, the officer in Decide; the static
    // site keeps no parts: the officer). The page starts as the analyst.
    if (hash.startsWith("#/case/")) {
      const step = await page.evaluate(() => document.querySelector(".part-link[aria-current='step']")?.id ?? "");
      await workAs(page, step.endsWith("prepare") ? "analyst" : "officer");
    }
    if (isStatic && name === "worklist") {
      // Relate loads in the browser: the header line says so once the nine checks have run there and match.
      const t0 = Date.now();
      await page.waitForFunction(() => /in your browser.*checks in/.test(document.querySelector(".relate-line")?.textContent ?? ""), null, { timeout: 60000 }).catch(() => {});
      const line = await page.evaluate(() => document.querySelector(".relate-line")?.textContent ?? "");
      if (!/in your browser.*checks in/.test(line) || /differ/.test(line)) errs.push(`relate line: ${line}`);
      errs.length || console.log(`   relate ready ${Date.now() - t0} ms after the first screen: ${line}`);
    }
    const info = await page.evaluate(() => ({
      h1: document.querySelector("main h1")?.textContent?.trim(),
      rows: document.querySelectorAll("table tbody tr").length,
      proof: document.querySelectorAll(".proof").length,
      drawing: !!document.querySelector("canvas, svg.rel-svg, .rel-drawing, [class*='rel-draw']"),
      rel: document.querySelector("#rel-h")?.parentElement?.innerText?.slice(0, 160).replace(/\s+/g, " "),
      graph: document.querySelector("#graph-h")?.parentElement?.innerText?.slice(0, 120).replace(/\s+/g, " "),
      worklistRows: document.querySelectorAll("a[href^='#/case/']").length,
    }));
    // 4p: nothing on screen is switched off: no disabled control and no "off in the demo" wording.
    const off = await page.evaluate(() => ({
      // 4ze: Accept/Reject wait for the officer (pd1: so do Hand over and the first question) (records opened, a reason) and say so in a visible hint: not "switched off".
      disabled: [...document.querySelectorAll("button[disabled], button[aria-disabled='true'], input[disabled], select[disabled]")]
        .filter((b) => !(b.closest("form.guess-decide, .first-look, .hand-over") && document.getElementById(b.getAttribute("aria-describedby") ?? "")?.textContent?.trim()))
        // ro1: the other person's part waits, with the line that says whose part it is.
        .filter((b) => !((b.closest(".role-lock") && document.getElementById("role-note")?.textContent?.trim())
          || (b.getAttribute("aria-describedby") === "brief-locked" && document.getElementById("brief-locked")?.textContent?.trim())))
        .map((b) => b.textContent?.trim() || b.getAttribute("aria-label")),
      words: /off in the demo|not recorded on made-up|analyst workspace/i.test(document.body.innerText),
    }));
    if (off.disabled.length) errs.push(`disabled controls: ${off.disabled.join(" | ")}`);
    if (off.words) errs.push("an 'off' or analyst phrase is on screen");
    // 4p: a flagged case opens with one line per link, each with its records.
    if (hash.startsWith("#/case/") && info.proof > 0) {
      info.linked = await page.evaluate(() => document.querySelectorAll(".why-linked-list li").length);
      if (!info.linked) errs.push("case: no 'Why these firms are linked' lines");
    }
    // 4zk: a group case page (2 or more firms) has one drawing high on the page, with every member as this case; and the
    // Graph page opened with a raw "+" in ?case= draws that group, not a default firm.
    if ((hash.startsWith("#/case/") && name.includes("+")) || name === "graph-group") {
      await page.waitForFunction(() => document.querySelectorAll("canvas").length > 0 && /This case/.test(document.body.textContent ?? ""), null, { timeout: 20000 }).catch(() => {});
      const g = await page.evaluate(() => ({
        sec: !!document.querySelector("section[aria-labelledby='gdraw-h']"),
        canvas: document.querySelectorAll(".rel-graph canvas").length,
        seeds: [...new Set((document.body.textContent ?? "").match(/This case(?:, the one asked)?: [^,.·]{1,40}/g) ?? [])].length,
        asked: /the one asked/.test(document.body.textContent ?? ""),
        // 4zn: the side panel open and the links table shown by default, no "Explore the drawing" gate.
        inspector: !!document.querySelector(".rel-graph .rel-inspector"),
        table: document.querySelectorAll(".rel-table").length,
        gate: [...document.querySelectorAll("button")].some((x) => /Explore the drawing/.test(x.textContent ?? "")),
        // 4zq: the case brief now comes first, the drawing right after it.
        belowBrief: (() => { const a = document.querySelector("section[aria-labelledby='gdraw-h']"), b = document.querySelector("section[aria-labelledby='brief-h']"); return !a || !b ? null : !!(b.compareDocumentPosition(a) & Node.DOCUMENT_POSITION_FOLLOWING); })(),
      }));
      info.group = g;
      const want = name === "graph-group" ? 2 : name.split("+").length;
      if (name !== "graph-group" && !g.sec) errs.push("group: no 'The links as a drawing' card");
      if (!g.canvas) errs.push("group: nothing drawn");
      if (g.seeds < want) errs.push(`group: ${g.seeds} of ${want} member firms marked as this case`);
      if (!g.asked) errs.push("group: the one asked is not named");
      if (!g.inspector) errs.push("drawing: the side panel is not open by default");
      if (!g.table) errs.push("drawing: the links table is not shown by default");
      if (g.gate) errs.push("drawing: an 'Explore the drawing' gate is back");
      if (name !== "graph-group" && g.belowBrief === false) errs.push("group: the drawing is not right after the case brief");
    }
    // 4zn: a one-firm case's drawing opens the same way: side panel open, table shown, no gate.
    if (name === "NV-T-061") {
      await page.waitForFunction(() => document.querySelectorAll(".rel-graph canvas").length > 0, null, { timeout: 20000 }).catch(() => {});
      const o = await page.evaluate(() => ({
        inspector: !!document.querySelector(".rel-graph .rel-inspector"),
        table: document.querySelectorAll(".rel-table").length,
        gate: [...document.querySelectorAll("button")].some((x) => /Explore the drawing/.test(x.textContent ?? "")),
      }));
      info.drawing = o;
      if (!o.inspector) errs.push("drawing: the side panel is not open by default");
      if (!o.table) errs.push("drawing: the links table is not shown by default");
      if (o.gate) errs.push("drawing: an 'Explore the drawing' gate is back");
    }
    // 4u: a bare #/graph opens on the worklist's top case two steps out, with a caption; pick a party in the table and
    // ask who else it deals with.
    if (name === "graph") {
      await page.waitForSelector(".rel-caption", { timeout: 20000 }).catch(() => {});
      info.caption = await page.evaluate(() => document.querySelector(".rel-caption")?.textContent?.slice(0, 90) ?? null);
      if (!info.caption || !info.caption.includes(wl[0].ref.split("+")[0])) errs.push(`graph: no first-picture caption naming ${wl[0].ref}`);
      const names = await page.evaluate(() => [...document.querySelectorAll(".rel-table button.linkish")].map((b) => b.textContent ?? ""));
      for (const nm of names.slice(0, 12)) {
        await page.locator(".rel-table button.linkish", { hasText: nm }).first().click();
        if (await page.getByRole("button", { name: "Who else does it deal with?" }).count()) { info.dealsFrom = nm; break; }
      }
      if (!info.dealsFrom) errs.push("graph: no party in the first picture offers 'Who else does it deal with?'");
      else {
        await page.getByRole("button", { name: "Who else does it deal with?" }).click();
        await page.waitForSelector(".deal-firms li", { timeout: 20000 }).catch(() => {});
        info.dealFirms = await page.evaluate(() => document.querySelectorAll(".deal-firms > li").length);
        if (!info.dealFirms) errs.push("graph: 'Who else' listed no firms");
      }
    }
    // 4p: #/graph?q=<starter> opens with the starter already run.
    if (name === "graph-starter") {
      await page.waitForFunction(() => /\d+ rows?[:,]|Query result/.test(document.querySelector(".rel-query")?.textContent ?? ""), null, { timeout: 20000 }).catch(() => {});
      info.starter = await page.evaluate(() => /(\d+) rows?[:,]/.exec(document.querySelector(".rel-query")?.textContent ?? "")?.[1] ?? null);
      if (info.starter === null) errs.push(`${name}: no starter query was run on open`);
    }
    // 4zq: on a case page the brief comes after "Why this case" and before the drawing (desktop) or Next step (phone);
    // Next step nudges to the brief until one exists; the links table shows at most 8 rows, then "Show all N links".
    if (hash.startsWith("#/case/")) {
      await page.waitForSelector("section[aria-labelledby='brief-h']", { timeout: 20000 }).catch(() => {});
      const o = await page.evaluate(() => {
        const y = (sel) => { const e = document.querySelector(sel); return e ? Math.round(e.getBoundingClientRect().top + scrollY) : null; };
        return {
          band: y("section[aria-labelledby='why-h']"), brief: y("section[aria-labelledby='brief-h']"), next: y("section[aria-labelledby='next-h']"),
          drawing: y("section[aria-labelledby='rel-h'], section[aria-labelledby='gdraw-h']"),
          nudge: [...document.querySelectorAll(".next-step a")].some((a) => a.textContent === "Read the case brief first"),
          letterBtn: [...document.querySelectorAll(".next-step button")].some((b) => b.textContent === "Draft information request"),
          parts: !!document.querySelector(".part-strip"),
          rows: document.querySelectorAll(".rel-table tbody tr").length,
          more: [...document.querySelectorAll(".rel-table-more button")].map((b) => b.textContent),
        };
      });
      info.order = o;
      if (o.brief != null && o.band != null && o.brief < o.band) errs.push("order: the brief is above 'Why this case'");
      if (o.brief != null && o.drawing != null && o.drawing < o.brief) errs.push("order: the drawing is above the case brief");
      // pd1 §7: a case in Decide puts its first question and Next step before the brief on phones.
      if (width < 1001 && !o.parts && o.brief != null && o.next != null && o.next < o.brief) errs.push("order (phone): Next step is above the case brief");
      if (o.letterBtn && o.brief != null && !o.nudge) errs.push("Next step: no 'Read the case brief first' before a brief exists");
      if (o.rows > 8) errs.push(`links table: ${o.rows} rows shown by default (cap 8)`);
      if (o.more.length && !/^Show all \d+ links$/.test(o.more[0] ?? "")) errs.push(`links table: odd button ${o.more[0]}`);
      if (name === "NV-T-055+NV-T-056+NV-T-057") {
        if (!o.more.length) errs.push("links table: the 13-dot circle shows no 'Show all N links'");
        else {
          const n = Number(/\d+/.exec(o.more[0])[0]);
          await page.locator(".rel-table-more button").click();
          const all = await page.evaluate(() => document.querySelectorAll(".rel-table tbody tr").length);
          if (all !== n) errs.push(`links table: Show all ${n} links showed ${all}`);
          await page.locator(".rel-table-more button", { hasText: "Show fewer" }).click();
        }
      }
    }
    // 4h: open every "Show the Cypher" so axe and the screenshot see the query text and the Run link.
    info.showCypher = await page.evaluate(() => {
      const ds = [...document.querySelectorAll("details.hit-more")].filter((d) => d.querySelector("summary")?.textContent === "Show the Cypher");
      ds.forEach((d) => { d.open = true; });
      return ds.length;
    });
    // 4e: on the demo firm and the first case, press "Brief me", wait for the brief, and open its first record card.
    if (name === "NV-T-047" || name === wl[0].ref) {
      const br = page.waitForResponse((r) => r.url().endsWith("/brief") || /\/api\/brief\/[^/]+\.json$/.test(r.url()), { timeout: 180000 });
      await page.getByRole("button", { name: "Brief me", exact: true }).click();
      const res = await br;
      const b = await res.json();
      info.brief = { status: res.status(), mode: b.mode, model: b.model, findings: b.findings?.length, cards: Object.keys(b.records ?? {}).length };
      await page.waitForSelector(".brief-out", { timeout: 10000 });
      if (res.status() !== 200 || !b.findings?.length) errs.push(`brief: ${res.status()}, ${b.findings?.length} findings`);
      const refs = b.findings?.flatMap((f) => f.refs) ?? [];
      if (refs.some((r) => !b.records?.[r])) errs.push("brief: a cited record has no card");
      // 4zw: records are behind one closed toggle per line; no model name or HTTP in a note; the group case's
      // no-check links sit in one closed fold.
      const first = await page.evaluate(() => ({
        refs: document.querySelectorAll(".brief-out .brief-ref").length,
        noteModel: [...document.querySelectorAll(".brief-out .brief-note")].some((n) => /gemma|gemini|HTTP/i.test(n.textContent ?? "")),
        context: [...document.querySelectorAll(".brief-out details.brief-context")].map((d) => d.open),
        trust: [...document.querySelectorAll(".brief-out details.brief-trust")].map((d) => d.open),
      }));
      info.briefFirst = first;
      if (name === "NV-T-047" && first.refs) errs.push(`brief: ${first.refs} record rows shown before any 'Rests on' was opened`);
      if (first.noteModel) errs.push("brief: a note names a model or an HTTP error");
      if (b.findings?.some((f) => f.context) && (first.context.length !== 1 || first.context[0])) errs.push(`brief: group case context fold ${JSON.stringify(first.context)}`);
      if (first.trust.length !== 1 || first.trust[0]) errs.push(`brief: 'How this brief was checked' fold ${JSON.stringify(first.trust)}`);
      await page.click(".brief-cites >> nth=0");
      await page.click(".brief-ref >> nth=0");
      if (!(await page.isVisible(".brief-card"))) errs.push("brief: the record card did not open");
      // 4r: three parts, the request text, and "Check the sources" with its labelled made-up claim removed.
      if (!b.may_say?.length || !b.ask?.length) errs.push(`brief: parts 2/3 missing (${b.may_say?.length}, ${b.ask?.length})`);
      await page.evaluate(() => document.querySelectorAll("details.brief-request").forEach((d) => { d.open = true; }));
      await page.evaluate(() => document.querySelectorAll("details.brief-trust").forEach((d) => { d.open = true; }));
      await page.getByRole("button", { name: "Check the sources", exact: true }).click();
      await page.waitForSelector(".brief-check .brief-checked li", { timeout: 60000 });
      const chk = await page.evaluate(() => ({
        ok: document.querySelectorAll(".brief-check .brief-checked li.ok").length,
        gone: [...document.querySelectorAll(".brief-check .brief-checked li.gone")].map((l) => l.textContent ?? ""),
        facts: document.querySelector(".brief-facts h3")?.textContent ?? "",
      }));
      info.sources = { kept: chk.ok, removed: chk.gone.length, facts: chk.facts };
      // 4r + 4w: the two demonstrations are removed (a record not in the store; a wrong amount for real records), nothing else.
      if (chk.gone.length !== 2 || !chk.gone.every((g) => g.includes("Demonstration"))
          || !chk.gone[0].includes("PAY-99999") || !chk.gone[1].includes("says "))
        errs.push(`sources: expected only the two demonstrations removed, got ${JSON.stringify(chk.gone)}`);
      if (!/claims? checked against the records/.test(chk.facts)) errs.push(`facts: no "claims checked" heading (${chk.facts})`);
      // 4zt part 5: the amounts a line's records give come from agent/facts.cypher; "Show the Cypher" under the count.
      const fq = page.locator(".brief-facts details.hit-more");
      if (b.checked?.query) {
        if (!(await fq.count())) errs.push("facts: no 'Show the Cypher' for the amounts query");
        else {
          if (!(await fq.first().evaluate((d) => d.open))) await fq.first().locator("summary").click();
          info.factsCypher = /PAID_FROM/.test((await fq.first().locator("pre").textContent()) ?? "");
          if (!info.factsCypher) errs.push("facts: the amounts query is not shown");
        }
      } else if (b.mode !== "offline") errs.push("facts: the brief carries no amounts query");
      // 4zo: "How the agent worked" is closed at first, lists the steps this run took (the rest greyed), and picking a
      // step lights the records it read in the drawing (at 390: lists them). Left open for axe and the screenshot.
      const box = page.locator("details.agent-steps-box");
      if (!(await box.count())) errs.push("agent steps: no 'How the agent worked'");
      else {
        if (await box.evaluate((d) => d.open)) errs.push("agent steps: open before it was asked for");
        await box.locator(":scope > summary").click();
        const steps = await page.evaluate(() => ({
          taken: document.querySelectorAll(".agent-step:not(.off)").length, off: document.querySelectorAll(".agent-step.off").length,
          // the officer's words only: the "Show the Cypher" block (4zt) holds the query, which may name its nodes
          words: (() => { const c = document.querySelector("details.agent-steps-box")?.cloneNode(true);
            c?.querySelectorAll(".hit-more").forEach((x) => x.remove()); return c?.textContent ?? ""; })(),
          cypher: document.querySelector("details.agent-steps-box .hit-more pre")?.textContent ?? "",
        }));
        info.agentSteps = { taken: steps.taken, notTaken: steps.off, runs: b.run?.steps?.map((s) => s.step) };
        if (!b.run || steps.taken < 2 || steps.taken + steps.off !== (b.procedure?.steps ?? []).filter((s) => s.kind !== "router").length)
          errs.push(`agent steps: ${steps.taken} taken + ${steps.off} not taken`);
        if (/procedure|cursor|StepRun|router/i.test(steps.words)) errs.push("agent steps: jargon on screen");
        if (!/NEXT\|ROUTES_TO/.test(steps.cypher)) errs.push("agent steps: no next-step Cypher (4zt)");
        else {                       // open it for axe and the screenshot
          await box.locator(".hit-more > summary").click();
          info.agentSteps = { ...info.agentSteps, cypher: true };
        }
        const first = box.locator(".agent-step .claim-point").first();
        if (await first.count()) {
          await first.click();
          const lit = await page.evaluate(() => ({
            dots: document.querySelectorAll(".brief-map [role=option][aria-selected=true]").length,
            list: document.querySelectorAll(".agent-step .claim-recs").length,
          }));
          info.agentSteps.lit = lit;
          if (!lit.dots && !lit.list) errs.push("agent steps: picking a step lit nothing");
        } else errs.push("agent steps: no step to pick");
      }
      // 4zm: Brief me on an unchanged case copy shows the kept brief, dated (no model call). fx1: then ONE action,
      // "Brief me again", in place of "Brief me" (never the two side by side).
      if (!isStatic && name === "NV-T-047") {
        if (await page.getByRole("button", { name: "Brief me", exact: true }).count()) {
          const again = page.waitForResponse((r) => r.url().endsWith("/brief"), { timeout: 180000 });
          await page.getByRole("button", { name: "Brief me", exact: true }).click();
          const kb = await (await again).json();
          await page.waitForSelector(".brief-out", { timeout: 10000 });
          info.reuse = { kept: !!kb.kept };
          if (!kb.kept) errs.push("reuse: the second Brief me was not the kept brief");
        } else info.reuse = { kept: true, already: true };
        const line = await page.locator(".brief-out .brief-status", { hasText: "not changed since" }).count();
        const btn = await page.getByRole("button", { name: "Brief me again", exact: true }).count();
        const plain = await page.getByRole("button", { name: "Brief me", exact: true }).count();
        Object.assign(info.reuse, { line, btn, plain });
        if (!line || btn !== 1 || plain) errs.push(`reuse: dated line ${line}, Brief me again ${btn}, Brief me ${plain}`);
      }
      // 4zq: with a brief out the nudge is gone and the letter offers the brief's questions, ticked; unticking one removes it.
      const draftBtn = page.locator(".next-step button", { hasText: "Draft information request" });
      if (await draftBtn.count()) {
        if (await page.locator(".next-step a", { hasText: "Read the case brief first" }).count()) errs.push("Next step: the nudge stays after the brief");
        if ((await draftBtn.getAttribute("aria-expanded")) !== "true") await draftBtn.click();
        const asks = await page.locator(".letter-asks input[type=checkbox]").count();
        info.letterAsks = asks;
        if (asks !== (b.ask ?? []).filter((a) => a.refs?.length).length) errs.push(`letter: ${asks} brief questions offered, brief has ${b.ask?.length}`);
        if (asks) {
          // 4zv: the letter names no office ids, so "Zephyr Pharma (NV-T-048)" reads "Zephyr Pharma" there.
          const q0 = (b.ask ?? []).filter((a) => a.refs?.length)[0].question.replace(/\s*\((?:NV-[A-Z]-\d+|[A-Z]{2,4}-\d{3,})\)/g, "");
          const has = async () => (await page.locator(".next-step .letter").textContent() ?? "").includes(q0);
          if (!(await has())) errs.push("letter: a ticked brief question is not in the letter");
          await page.locator(".letter-asks input[type=checkbox]").first().uncheck();
          // fin1: the letter is rebuilt in an effect after the tick changes, one render later; give it up to 3 s.
          let still = await has();
          for (let t = 0; still && t < 30; t++) { await page.waitForTimeout(100); still = await has(); }
          if (still) errs.push("letter: an unticked brief question is still in the letter");
          await page.locator(".letter-asks input[type=checkbox]").first().check();
        }
      }
    }
    // 4zd / 4zu part 5: on two demo firms with agent links, ask the agent; each suggestion shows what the checks would find.
    if (name === "NV-T-043" || name === "NV-T-051") {
      if (isStatic) await workAs(page, "analyst");      // no parts there: judging links is the analyst's
      const gr = page.waitForResponse((r) => r.url().endsWith("/guesses") && r.request().method() === "POST" || r.url().includes("propose"), { timeout: 180000 }).catch(() => null);
      await page.getByRole("button", { name: /Ask the AI agent (for missing links|again)/ }).click({ timeout: 90000 });
      await gr;
      await page.waitForSelector(".sugg-agent article.guess", { timeout: 60000 }).catch(() => errs.push("guesses: none shown"));
      info.guesses = await page.evaluate(() => [...document.querySelectorAll(".sugg-agent article.guess h4")].map((h) => h.textContent));
      // The click scrolls the page; a table row under the sticky header reads as "obscured" to axe. Back to the top.
      await page.evaluate(() => window.scrollTo(0, 0));
    }
    // 4zu part 5: the record-matching card on the linkage demo case. Before any press: no ids, no "weight", no settings
    // name outside closed folds; the lead comes before the why columns; each pair once. Then the officer rejects the pair
    // that changes nothing, and the server refuses to list it as a suggestion again (409, the officer's reason).
    if (name === meta.demo.linkage) {
      await workAs(page, "analyst");
      const card = page.locator("section[aria-labelledby='guess-h']");
      await card.locator(".matches article.guess").first().waitFor({ timeout: 60000 }).catch(() => errs.push("matches: no pair shown"));
      const seen = await card.evaluate((el) => {
        const c = el.cloneNode(true);
        c.querySelectorAll("details:not([open]) > :not(summary)").forEach((x) => x.remove());
        const txt = c.textContent ?? "";
        const arts = [...el.querySelectorAll("article.guess")].map((x) => x.getAttribute("data-pair"));
        const first = el.querySelector(".matches article.guess");
        const lead = first?.querySelector(".sugg-lead"), why = first?.querySelector(".sugg-why");
        return { ids: (txt.match(/(?<!G-)\bNV-[TP]-\d+/g) ?? []).length, weight: /\bweight\b/i.test(txt), settings: /linkage-1/.test(txt),
                 dup: arts.length - new Set(arts).size, leadFirst: !!lead && !!why && !!(lead.compareDocumentPosition(why) & Node.DOCUMENT_POSITION_FOLLOWING),
                 lead: lead?.textContent ?? "" };
      });
      info.matchCard = seen;
      if (seen.ids) errs.push(`matches: ${seen.ids} record ids on screen before any fold is opened`);
      if (seen.weight) errs.push("matches: 'weight' on screen before any fold is opened");
      if (seen.settings) errs.push("matches: settings name on screen before any fold is opened");
      if (seen.dup) errs.push("matches: a pair shown twice");
      if (!seen.leadFirst) errs.push("matches: the lead sentence does not come before the why columns");
      if (!/check R4 would raise/.test(seen.lead)) errs.push(`matches: lead lacks "check R4 would raise": ${seen.lead}`);
      const quiet = card.locator("details.match-quiet");
      if (await quiet.count()) {
        if (!(await quiet.evaluate((d) => d.open))) await quiet.locator(":scope > summary").click();
        const art = quiet.locator("article.guess").first();
        const pair = (await art.getAttribute("data-pair")) ?? "";
        if (await art.locator("form.guess-decide").count()) {
          await art.locator(".sugg-cites").click();
          for (const r of await art.locator(".sugg-ref").all()) await r.click();
          await art.locator("input[type=text]").fill("Different dates of birth on the two entries");
          info.acceptEnabled = await art.getByRole("button", { name: /^Accept/ }).isEnabled();
          await art.getByRole("button", { name: /^Reject/ }).click();
          if (info.acceptEnabled === false) errs.push("decide: Accept stayed disabled after opening every record");
        }
        await card.locator(`article.guess[data-pair="${pair}"] .guess-decided.rejected`).waitFor({ timeout: 60000 }).catch(() => errs.push("decide: rejection not shown"));
        if (!isStatic) {
          const [a, b] = pair.split("|");
          const r = await fetch(`${base}/api/case/${name}/match`, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ a, b }) });
          const j = await r.json().catch(() => ({}));
          info.refusedAgain = r.status;
          if (r.status !== 409 || !/ruled|already/.test(j.error ?? "")) errs.push(`decide: a rejected pair is not refused (${r.status} ${j.error})`);
        }
      }
    }
    // 4zi: test the explanations on two demo firms; each row lists records for and against, no score anywhere.
    if (name === "NV-T-047" || name === "NV-T-043") {
      // pd1: a case in Prepare holds no explanations card; Decide's view (read-only while in Prepare) does.
      if (await page.locator('#part-link-prepare[aria-current="step"]').count()) {
        await page.click("#part-link-decide");
        await page.waitForSelector("section[aria-labelledby='expl-h']", { timeout: 20000 }).catch(() => errs.push("explanations: no card in Decide's view"));
      }
      await page.getByRole("button", { name: /Test (the explanations|them again)/ }).click();
      await page.waitForSelector("table.expl-table tbody tr.expl-row", { timeout: 120000 }).catch(() => errs.push("explanations: none shown"));
      info.explanations = await page.evaluate(() => [...document.querySelectorAll("table.expl-table .expl-title")].map((t) => t.textContent));
      const txt = await page.locator("section[aria-labelledby='expl-h']").textContent();
      if (/\bscore\b|most likely|best fit|winner|probabilit|confidence/i.test(txt ?? "")) errs.push("explanations: a score or ranking on screen");
      if ((info.explanations ?? []).length < 2) errs.push("explanations: fewer than 2 rows");
    }
    await page.addScriptTag({ content: axeSrc });
    const ax = await page.evaluate(async () => {
      // @ts-ignore
      const r = await window.axe.run(document, { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"] } });
      return r.violations.map((v) => `${v.impact} ${v.id} (${v.nodes.length})`);
    });
    const hscroll = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
    if (name === "graph") {
      // Run a query on Relate through the Cypher box and wait for the answer. The first picture opens on Search (4u).
      if (!(await page.locator(".rel-cypher-text").count()))
        await page.getByRole("group", { name: "Ask the graph by" }).getByRole("button", { name: "Cypher", exact: true }).click();
      await page.fill(".rel-cypher-text", "MATCH path = (t1:Taxpayer)<-[:DIRECTS]-(p:Person)-[:DIRECTS]->(t2:Taxpayer)\nWHERE t1.id < t2.id\nRETURN path LIMIT 100");
      if (isStatic) {
        await page.click(".rel-cypher-bar .btn.primary");
        await page.waitForTimeout(4000);
        info.cypherStatus = 200;
      } else {
        const cy = page.waitForResponse((r) => r.url().endsWith("/api/graph/cypher"));
        await page.click(".rel-cypher-bar .btn.primary");
        info.cypherStatus = (await cy).status();
        await page.waitForTimeout(2000);
      }
      info.cypher = await page.evaluate(() => document.querySelector(".rel-query")?.innerText?.slice(-200).replace(/\s+/g, " "));
      // 4u: the director pairs are separate groups; each is named beside the drawing.
      info.groups = await page.evaluate(() => [...document.querySelectorAll(".rel-groups li")].slice(0, 2).map((l) => l.textContent));
      if (!(await page.locator(".rel-groups").count())) errs.push("graph: the query's separate groups are not named");
    }
    if (name === "graph-finding") {
      // The finding's query is already in the box (put there from the case page's link); run it as it stands.
      info.filled = await page.evaluate(() => document.querySelector(".rel-cypher-text")?.value?.includes("all(m IN ['NV-T-047', 'NV-T-048']"));
      if (!info.filled) errs.push("graph-finding: the Cypher box was not filled with the finding's query");
      let ans;
      if (isStatic) {
        // No request to watch: ask the page's own Relate the same query through the module the page uses.
        await page.click(".rel-cypher-bar .btn.primary");
        await page.waitForTimeout(4000);
        const n = await page.evaluate(() => Number(/Query result: (\d+) row/.exec(document.body.innerText)?.[1] ?? -1));
        ans = { rows: { length: n } };
        info.cypherStatus = 200;
      } else {
        const cy = page.waitForResponse((r) => r.url().endsWith("/api/graph/cypher"));
        await page.click(".rel-cypher-bar .btn.primary");
        info.cypherStatus = (await cy).status();
        ans = await (await cy).json();
      }
      info.findingRows = ans.rows?.length;
      if (info.cypherStatus !== 200 || ans.rows?.length !== 1) errs.push(`graph-finding: answer ${info.cypherStatus}, ${ans.rows?.length} rows`);
      await page.waitForTimeout(1500);
    }
    if (["worklist", "graph", "graph-starter", "graph-finding", "graph-group", wl[0].ref, wl.find((r) => r.kind === "group")?.ref, "NV-T-047", "NV-T-043"].includes(name))
      await page.screenshot({ path: `${shots}/${name.replace(/\+/g, "_")}-${width}.png`, fullPage: true });
    const problems = [...errs, ...ax.map((a) => `axe ${a}`), ...(hscroll ? ["horizontal scroll"] : [])];
    bad += problems.length;
    console.log(`${width} ${name}: ${JSON.stringify(info)}`);
    for (const p of problems) console.log(`   ! ${p}`);
  }
  // ro1: a Prepare case and a Decide case, each as both people. The owner works it with no role line; the other
  // person sees it read-only: the line "This is the …'s part" with a switch button, and the part's main action waits.
  const roleCases = {};
  for (const r of [...refs]) {
    if (roleCases.prepare && roleCases.decide) break;
    await page.goto(`${base}/#/case/${r}`);
    await page.waitForSelector("main h1", { timeout: 15000 });
    await page.waitForTimeout(1200);
    const step = await page.evaluate(() => document.querySelector(".part-link[aria-current='step']")?.id ?? (document.querySelector(".part-strip") ? "" : "none"));
    const part = step.endsWith("prepare") ? "prepare" : step.endsWith("decide") || (isStatic && step === "none") ? "decide" : null;
    if (part && !roleCases[part]) roleCases[part] = r;
  }
  if (!roleCases.decide) { bad++; console.log(`${width} roles: no open Decide case found`); }
  if (!isStatic && !roleCases.prepare) { bad++; console.log(`${width} roles: no open Prepare case found`); }
  for (const [part, r] of Object.entries(roleCases)) {
    for (const role of ["analyst", "officer"]) {
      errs.length = 0;
      await page.goto(`${base}/#/case/${r}`);
      await page.waitForSelector("main h1", { timeout: 15000 });
      await workAs(page, role);
      await page.waitForTimeout(1200);
      const owner = part === "prepare" ? "analyst" : "officer";
      const v = await page.evaluate(() => ({
        pressed: document.querySelector(".role-switch button[aria-pressed='true']")?.textContent ?? "",
        note: document.getElementById("role-note")?.textContent ?? "",
        handover: document.querySelector(".hand-over button[type=submit]")?.disabled ?? null,
        brief: document.getElementById("brief-me")?.disabled ?? null,
        locked: document.querySelectorAll(".role-lock").length,
      }));
      if (!v.pressed.includes(role === "analyst" ? "Ana Lind" : "Ben Okoro")) errs.push(`roles: the header does not show ${role} working (${v.pressed})`);
      if (role === owner) {
        if (v.note) errs.push(`roles: a role line for the part's own person: ${v.note}`);
        if (part === "decide" && v.brief === true) errs.push("roles: Brief me waits for the officer");
      } else {
        if (!/This is the (analyst|officer)’s part.*Switch to/.test(v.note)) errs.push(`roles: no line saying whose part it is (${v.note || "none"})`);
        if (part === "prepare" && v.handover === false) errs.push("roles: Hand over works for the officer");
        if (part === "decide" && v.brief === false) errs.push("roles: Brief me works for the analyst");
      }
      await page.addScriptTag({ content: axeSrc });
      const ax = await page.evaluate(async () => {
        // @ts-ignore
        const x = await window.axe.run(document, { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"] } });
        return x.violations.map((q) => `${q.impact} ${q.id} (${q.nodes.length})`);
      });
      const hscroll = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
      await page.screenshot({ path: `${shots}/roles-${part}-as-${role}-${width}.png`, fullPage: false });
      const problems = [...errs.filter((x) => !/http 403/.test(x)), ...ax.map((a) => `axe ${a}`), ...(hscroll ? ["horizontal scroll"] : [])];
      bad += problems.length;
      console.log(`${width} roles ${part} ${r} as ${role}: ${JSON.stringify(v)}`);
      for (const q of problems) console.log(`   ! ${q}`);
    }
  }
  await workAs(page, "analyst");
  await ctx.close();
}
// ro2: the closed case that came back, before and after "Open a second review" (server only; the static site says it
// needs the server). Before: the analyst sees the button greyed with the role line, the officer can press it. The
// officer presses it at 1440; after: the "Second review" card and the first review read-only, at both widths.
if (!isStatic) {
  const closedNow = (await (await fetch(`${base}/api/closed`)).json()).closed ?? {};
  const back = Object.entries(closedNow).find(([, c]) => c.recheck && c.recheck.holds === false)?.[0];
  const pages = {};
  for (const width of [1440, 390]) {
    const ctx = await browser.newContext({ viewport: { width, height: width > 500 ? 900 : 844 } });
    const page = await ctx.newPage();
    page.errs = [];
    page.on("console", (m) => { if ((m.type() === "error" || m.type() === "warning") && !/GL Driver Message/.test(m.text())) page.errs.push(`${m.type()}: ${m.text()}`); });
    page.on("pageerror", (e) => page.errs.push(`pageerror: ${e.message}`));
    page.on("response", (r) => { if (r.status() >= 400) page.errs.push(`http ${r.status()}: ${r.url()}`); });
    pages[width] = page;
  }
  const look = async (page, width, name, extra = []) => {
    await page.addScriptTag({ content: axeSrc });
    const ax = await page.evaluate(async () => {
      // @ts-ignore
      const x = await window.axe.run(document, { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"] } });
      return x.violations.map((q) => `${q.impact} ${q.id} (${q.nodes.length})`);
    });
    const hscroll = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
    await page.screenshot({ path: `${shots}/${name}-${width}.png`, fullPage: false });
    const problems = [...page.errs, ...extra, ...ax.map((a) => `axe ${a}`), ...(hscroll ? ["horizontal scroll"] : [])];
    page.errs.length = 0;
    bad += problems.length;
    console.log(`${width} ${name}`);
    for (const q of problems) console.log(`   ! ${q}`);
  };
  if (!back) console.log("ro2: no closed case came back; the second review is not shown");
  else {
    for (const width of [1440, 390]) {
      const page = pages[width];
      for (const role of ["analyst", "officer"]) {
        await page.goto(`${base}/#/case/${back}`);
        await page.waitForSelector("main h1", { timeout: 15000 });
        await workAs(page, role);
        const btn = page.getByRole("button", { name: "Open a second review" });
        await btn.waitFor({ timeout: 30000 }).catch(() => null);
        const extra = [];
        if (!(await btn.count())) extra.push("ro2: no 'Open a second review' button");
        else {
          if ((await btn.isEnabled()) !== (role === "officer")) extra.push(`ro2: the button is ${role === "officer" ? "disabled" : "enabled"} for the ${role}`);
          await btn.scrollIntoViewIfNeeded();
        }
        await look(page, width, `ro2-before-as-${role}`, extra);
      }
    }
    const page = pages[1440];
    await page.getByRole("button", { name: "Open a second review" }).click();
    await page.getByRole("button", { name: "Open the second review" }).click();
    await page.waitForSelector("#second-review-h", { timeout: 120000 }).catch(() => { page.errs.push("ro2: no 'Second review' card after opening"); });
    for (const width of [1440, 390]) {
      const pg = pages[width];
      await pg.goto(`${base}/#/case/${back}`);
      await pg.reload();      // the same address: a goto alone keeps the page as it was before the reopen
      await pg.waitForSelector("#second-review-h", { timeout: 30000 }).catch(() => pg.errs.push("ro2: no 'Second review' card"));
      await pg.waitForTimeout(1200);
      const text = await pg.evaluate(() => document.querySelector(".second-review")?.textContent ?? "");
      const extra = /The first review was closed .* Sealed, fingerprint [0-9a-f]{12}; it no longer holds after/.test(text) ? [] : [`ro2: the card's line is not as asked: ${text.slice(0, 200)}`];
      await pg.locator(".second-review").scrollIntoViewIfNeeded();
      await look(pg, width, "ro2-after", extra);
      await pg.locator("#first-review > summary").click();
      await pg.getByRole("button", { name: "Check this review again" }).click();
      await pg.locator("#check-again-out-1 .verify-same").waitFor({ timeout: 60000 }).catch(() => pg.errs.push("ro2: the first review's seal did not check out"));
      await pg.locator("#first-review").scrollIntoViewIfNeeded();
      await look(pg, width, "ro2-first-review");
    }
    await pg_worklist(pages[1440]);
  }
  async function pg_worklist(pg) {
    await pg.goto(`${base}/#/?status=second`);
    await pg.waitForSelector("main h1", { timeout: 15000 });
    await pg.waitForTimeout(1500);
    const txt = await pg.evaluate(() => document.querySelector("main")?.textContent ?? "");
    await look(pg, 1440, "ro2-worklist", /Second review · /.test(txt) ? [] : ["ro2: the worklist does not say 'Second review'"]);
  }
  for (const pg of Object.values(pages)) { await workAs(pg, "analyst"); await pg.context().close(); }
}
await browser.close();
console.log(`problems: ${bad}`);
process.exitCode = bad ? 1 : 0;
