// R4 — Common director, trade between them, nobody declares it
// One person directs, or holds at least 25% of, both firms (company register); the two pay each other at least the
// floor in the window (bank feed); neither income tax return lists the other as related.
MATCH (a:Taxpayer)-[s:SHARES_DIRECTOR]->(b:Taxpayer)
MATCH (p:Person {id: s.via})-[ra:DIRECTS|OWNS]->(a), (p)-[rb:DIRECTS|OWNS]->(b)
WHERE (type(ra) = 'DIRECTS' OR ra.sharePct >= 25) AND (type(rb) = 'DIRECTS' OR rb.sharePct >= 25)
  AND NOT EXISTS { MATCH (a)-[:FILED]->(:CitReturn)-[:DISCLOSES_RELATED]->(b) }
  AND NOT EXISTS { MATCH (b)-[:FILED]->(:CitReturn)-[:DISCLOSES_RELATED]->(a) }
MATCH (a)-[:HOLDS]->(xa:BankAccount), (b)-[:HOLDS]->(xb:BankAccount)
MATCH (pm:Payment)-[:PAID_FROM]->(x1:BankAccount), (pm)-[:PAID_TO]->(x2:BankAccount)
WHERE ((x1 = xa AND x2 = xb) OR (x1 = xb AND x2 = xa))
  AND pm.valueDate >= date($from) AND pm.valueDate <= date($to)
WITH a, b, p, ra, rb, collect(DISTINCT pm) AS ps
WITH a, b, p, ra, rb, ps, reduce(s = 0.0, q IN ps | s + q.amount) AS trade
WHERE trade >= $floor
RETURN [a.id, b.id] AS members, trade AS value,
       p.label + ' is on the company register of both ' + a.label + ' and ' + b.label + '; they paid each other ' +
       toString(toInteger(trade)) + ' XTS in ' + toString(size(ps)) + ' bank payments; neither declares the other as related' AS why,
       [ra.sourcePk, rb.sourcePk] + [q IN ps | q.id] AS refs
