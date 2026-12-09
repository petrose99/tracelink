// Worklist — the nine checks' findings grouped into cases, in queue order (step 4zt part 2).
// Runs on the findings graph (checks/findings.py): (:Finding {check, key, value})-[:ON]->(:Taxpayer),
// -[:CITES]->(:Record {kind, party, amount}). One case per set of members (key = member ids joined by +).
// A member's amount on a finding: its value when the finding is on one firm, else the money in the records it cites
// whose party is that member (payments it made, customs values it declared, tax it left unpaid). Its amount on the
// case is the largest over the case's findings. Members are listed by amount (the addressee first); findings by value;
// cases by their largest finding. The first $slots are asked this month ('slot'), the rest wait ('queued').
// Each case's part (step pd1): 'prepare' when any of its findings comes from a check whose route (:Setting {name: 'route'}) says
// prepare, or from a check with no route at all (no blind run of its own); else 'decide'. The routes are written
// from checks/routing-settings.json by tracelink/routing.py; `prepare` lists the checks that sent the case there.
// $money: the record kinds that carry money; $slots: how many cases are asked this month.
MATCH (f:Finding)-[:ON]->(t:Taxpayer)
OPTIONAL MATCH (f)-[:CITES]->(r:Record)
  WHERE r.party = t.id AND r.kind IN $money AND r.amount <> 0
WITH f, t, sum(coalesce(r.amount, 0)) AS paid
WITH f.key AS key, t.id AS member,
     max(CASE WHEN size(f.members) = 1 THEN f.value ELSE round(paid * 100) / 100.0 END) AS amount
WITH key, member, amount ORDER BY key, amount DESC, member
WITH key, collect({id: member, amount: amount}) AS members
MATCH (f:Finding {key: key})
OPTIONAL MATCH (cr:Setting {name: 'route', check: f.check})
WITH key, members, f, CASE WHEN cr IS NULL OR cr.part <> 'decide' THEN f.check END AS prep
ORDER BY f.value DESC, f.check
WITH key, members, collect(f.id) AS findings, max(f.value) AS value, collect(f.check)[0] AS lead,
     collect(DISTINCT prep) AS prepare
ORDER BY value DESC, key
WITH collect({key: key, members: members, findings: findings, value: value, lead: lead, prepare: prepare}) AS cases
UNWIND range(0, size(cases) - 1) AS i
RETURN cases[i].key AS key, cases[i].members AS members, cases[i].members[0].id AS addressee,
       cases[i].findings AS findings, cases[i].lead AS lead, cases[i].value AS value, i + 1 AS position,
       CASE WHEN size(cases[i].prepare) > 0 THEN 'prepare' ELSE 'decide' END AS part, cases[i].prepare AS prepare,
       CASE WHEN i < $slots THEN 'slot' ELSE 'queued' END AS status
