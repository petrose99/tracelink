// R3 — Same agent, same supplier, same goods, same price
// Two importers that use the same clearing agent bring in the same goods (HS code) from the same foreign supplier
// through that agent, each at least the floor in the window, at unit values within 5% of each other — unless both
// declare the supplier as related, or a third importer pays that supplier the same price for the same goods (then
// it is the supplier's list price, not a price the two share).
MATCH (t:Taxpayer)<-[:IMPORTED_BY]-(d:Declaration)-[:DECLARED_BY]->(g:ClearingAgent), (d)-[:SUPPLIED_BY]->(f:ForeignParty)
WHERE d.dateRegistered >= date($from) AND d.dateRegistered <= date($to)
WITH t, g, f, d.hsCode AS hs, collect(d) AS ds, sum(d.customsValue) AS v, sum(d.units) AS n
WHERE v >= $floor
WITH g, f, hs, collect({t: t, ds: ds, v: v, u: v / n}) AS xs
WHERE size(xs) >= 2
UNWIND xs AS x
UNWIND xs AS y
WITH g, f, hs, x, y, x.t AS a, y.t AS b
WHERE a.id < b.id AND abs(x.u - y.u) <= 0.05 * (x.u + y.u) / 2
MATCH (a)-[:SHARES_AGENT {via: g.id}]->(b)
WHERE NOT EXISTS { MATCH (c:Taxpayer)<-[:IMPORTED_BY]-(dc:Declaration)-[:SUPPLIED_BY]->(f)
                   WHERE c <> a AND c <> b AND dc.hsCode = hs
                     AND dc.dateRegistered >= date($from) AND dc.dateRegistered <= date($to)
                     AND abs(dc.unitValue - (x.u + y.u) / 2) <= 0.05 * (x.u + y.u) / 2 }
  AND NOT (EXISTS { MATCH (a)-[:FILED]->(:CitReturn)-[:DISCLOSES_RELATED]->(f) }
           AND EXISTS { MATCH (b)-[:FILED]->(:CitReturn)-[:DISCLOSES_RELATED]->(f) })
RETURN [a.id, b.id] AS members, x.v + y.v AS value,
       a.label + ' and ' + b.label + ' both import HS ' + hs + ' from ' + f.label + ' through ' + g.label +
       ' at ' + toString(toInteger(x.u * 100) / 100.0) + ' and ' + toString(toInteger(y.u * 100) / 100.0) +
       ' XTS a unit (' + toString(toInteger(x.v + y.v)) + ' XTS in all)' AS why,
       [g.id, f.id] + [d IN x.ds | d.id] + [d IN y.ds | d.id] AS refs
