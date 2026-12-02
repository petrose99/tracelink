// R4 — Common director, trade between them, nobody declares it
// One person directs, or holds at least 25% of, both firms (company register), or the two firms' register entries
// name people whose names are one slip of the pen apart (perhaps one person entered twice); the two pay each other
// at least the floor in the window (bank feed); neither income tax return lists the other as related.
MATCH (pa:Person)-[ra:DIRECTS|OWNS]->(a:Taxpayer)
WHERE type(ra) = 'DIRECTS' OR ra.sharePct >= 25
MATCH (pa)-[:SAME_NAME*0..1]-(pb:Person)-[rb:DIRECTS|OWNS]->(b:Taxpayer)
WHERE a.id < b.id AND (type(rb) = 'DIRECTS' OR rb.sharePct >= 25)
  AND NOT EXISTS { MATCH (a)-[:FILED]->(:CitReturn)-[:DISCLOSES_RELATED]->(b) }
  AND NOT EXISTS { MATCH (b)-[:FILED]->(:CitReturn)-[:DISCLOSES_RELATED]->(a) }
WITH a, b, collect({pa: pa, pb: pb, ra: ra, rb: rb}) AS whos
WITH a, b, head([x IN whos WHERE x.pa = x.pb] + whos) AS who
MATCH (a)-[:HOLDS]->(xa:BankAccount)<-[r1:PAID_FROM|PAID_TO]-(pm:Payment)-[r2:PAID_FROM|PAID_TO]->(xb:BankAccount)<-[:HOLDS]-(b)
WHERE type(r1) <> type(r2) AND pm.valueDate >= date($from) AND pm.valueDate <= date($to)
WITH a, b, who, collect(DISTINCT pm) AS ps
WITH a, b, who, ps, reduce(s = 0.0, q IN ps | s + q.amount) AS trade
WHERE trade >= $floor
RETURN [a.id, b.id] AS members, trade AS value,
       CASE WHEN who.pa = who.pb
            THEN who.pa.label + ' is on the company register of both ' + a.label + ' and ' + b.label
            ELSE who.pa.label + ' (on the register of ' + a.label + ') and ' + who.pb.label + ' (on the register of ' +
                 b.label + ') are one slip of the pen apart, perhaps one person entered twice' END +
       '; they paid each other ' + toString(toInteger(trade)) + ' XTS in ' + toString(size(ps)) +
       ' bank payments; neither declares the other as related' AS why,
       [who.ra.sourcePk, who.rb.sourcePk] + [q IN ps | q.id] AS refs
