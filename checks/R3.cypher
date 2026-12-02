// R3 — Same agent, same supplier, same goods, same price
// Two importers that use the same clearing agent bring in the same goods (HS code) from the same foreign supplier
// through that agent, each at least the floor in the window, at unit values within 5% of each other — unless both
// declare the supplier as related.
MATCH (a:Taxpayer)-[s:SHARES_AGENT]->(b:Taxpayer)
MATCH (g:ClearingAgent {id: s.via})
MATCH (a)<-[:IMPORTED_BY]-(da:Declaration)-[:DECLARED_BY]->(g), (da)-[:SUPPLIED_BY]->(f:ForeignParty)
MATCH (b)<-[:IMPORTED_BY]-(db:Declaration)-[:DECLARED_BY]->(g), (db)-[:SUPPLIED_BY]->(f)
WHERE da.hsCode = db.hsCode
  AND da.dateRegistered >= date($from) AND da.dateRegistered <= date($to)
  AND db.dateRegistered >= date($from) AND db.dateRegistered <= date($to)
WITH a, b, g, f, da.hsCode AS hs, collect(DISTINCT da) AS das, collect(DISTINCT db) AS dbs
WITH a, b, g, f, hs, das, dbs,
     reduce(s = 0.0, d IN das | s + d.customsValue) AS va, reduce(s = 0.0, d IN dbs | s + d.customsValue) AS vb,
     reduce(n = 0, d IN das | n + d.units) AS na, reduce(n = 0, d IN dbs | n + d.units) AS nb
WITH a, b, g, f, hs, das, dbs, va, vb, va / na AS ua, vb / nb AS ub
WHERE va >= $floor AND vb >= $floor AND abs(ua - ub) <= 0.05 * (ua + ub) / 2
  AND NOT (EXISTS { MATCH (a)-[:FILED]->(:CitReturn)-[:DISCLOSES_RELATED]->(f) }
           AND EXISTS { MATCH (b)-[:FILED]->(:CitReturn)-[:DISCLOSES_RELATED]->(f) })
RETURN [a.id, b.id] AS members, va + vb AS value,
       a.label + ' and ' + b.label + ' both import HS ' + hs + ' from ' + f.label + ' through ' + g.label +
       ' at ' + toString(toInteger(ua * 100) / 100.0) + ' and ' + toString(toInteger(ub * 100) / 100.0) +
       ' XTS a unit (' + toString(toInteger(va + vb)) + ' XTS in all)' AS why,
       [g.id, f.id] + [d IN das | d.id] + [d IN dbs | d.id] AS refs
