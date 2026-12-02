// R2 — Foreign owner ships goods in, no related party declared
// A foreign party that owns shares in a firm (company register) consigns goods to it worth at least the floor in
// the window (customs), and the firm's income tax return declares no related party at all.
MATCH (f:ForeignParty)-[o:OWNS]->(t:Taxpayer)
MATCH (d:Declaration)-[:IMPORTED_BY]->(t), (d)-[:SUPPLIED_BY]->(f)
WHERE d.dateRegistered >= date($from) AND d.dateRegistered <= date($to)
WITH f, t, o, sum(d.customsValue) AS v, collect(d.id) AS ds
WHERE v >= $floor AND NOT EXISTS { MATCH (t)-[:FILED]->(:CitReturn)-[:DISCLOSES_RELATED]->() }
RETURN [t.id] AS members, v AS value,
       f.label + ' (' + f.country + ') owns ' + toString(o.sharePct) + '% of ' + t.label + ' and shipped it goods worth ' +
       toString(toInteger(v)) + ' XTS in ' + toString(size(ds)) + ' customs declarations, but ' + t.label +
       ' declares no related party' AS why,
       [o.sourcePk, f.id] + ds AS refs
