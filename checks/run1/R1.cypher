// R1 — Shared foreign payee, never declared related
// Two or more firms each pay the same foreign party at least the floor in the window (bank feed), each lists it
// as a payee on its withholding return, and none lists it as a related party on its income tax return.
MATCH (f:ForeignParty)-[:HOLDS]->(:BankAccount)<-[:PAID_TO]-(p:Payment)-[:PAID_FROM]->(:BankAccount)<-[:HOLDS]-(t:Taxpayer)
WHERE p.valueDate >= date($from) AND p.valueDate <= date($to)
WITH f, t, sum(p.amount) AS paid, collect(p.id) AS ps
WHERE paid >= $floor
MATCH (t)-[:FILED]->(w:WhtReturn)-[:REPORTS_PAYEE]->(f)
WHERE NOT EXISTS { MATCH (t)-[:FILED]->(:CitReturn)-[:DISCLOSES_RELATED]->(f) }
WITH f, collect({t: t.id, label: t.label, paid: paid, ps: ps, w: w.id}) AS xs
WHERE size(xs) >= 2
RETURN [x IN xs | x.t] AS members,
       reduce(s = 0.0, x IN xs | s + x.paid) AS value,
       toString(size(xs)) + ' firms (' + reduce(s = '', x IN xs | s + CASE WHEN s = '' THEN '' ELSE ', ' END + x.label) +
       ') each paid ' + f.label + ' in ' + f.country + ' over ' + toString(toInteger($floor)) +
       ' XTS and list it as a payee on their withholding return, but none declares it as a related party' AS why,
       [f.id] + reduce(r = [], x IN xs | r + x.ps + [x.w]) AS refs
