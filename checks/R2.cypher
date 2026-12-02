// R2 — Foreign owner trades with its firm, no related party declared
// A foreign party that owns shares in a firm (company register) ships goods to it (customs) or is paid by it (bank
// feed: fees, royalties, charges), together worth at least the floor in the window, and the firm's income tax
// return declares no related party at all.
MATCH (f:ForeignParty)-[o:OWNS]->(t:Taxpayer)
WHERE NOT EXISTS { MATCH (t)-[:FILED]->(:CitReturn)-[:DISCLOSES_RELATED]->() }
CALL {
  WITH f, t
  OPTIONAL MATCH (d:Declaration)-[:IMPORTED_BY]->(t)
  WHERE (d)-[:SUPPLIED_BY]->(f) AND d.dateRegistered >= date($from) AND d.dateRegistered <= date($to)
  RETURN coalesce(sum(d.customsValue), 0.0) AS goods, collect(d.id) AS ds
}
CALL {
  WITH f, t
  OPTIONAL MATCH (t)-[:HOLDS]->(:BankAccount)<-[:PAID_FROM]-(p:Payment)-[:PAID_TO]->(:BankAccount)<-[:HOLDS]-(f)
  WHERE p.valueDate >= date($from) AND p.valueDate <= date($to)
  RETURN coalesce(sum(p.amount), 0.0) AS paid, collect(p.id) AS ps
}
WITH f, t, o, goods, ds, paid, ps
WHERE goods + paid >= $floor
RETURN [t.id] AS members, goods + paid AS value,
       f.label + ' (' + f.country + ') owns ' + toString(o.sharePct) + '% of ' + t.label + ' and ' +
       CASE WHEN goods > 0 AND paid > 0
            THEN 'shipped it goods worth ' + toString(toInteger(goods)) + ' XTS in ' + toString(size(ds)) +
                 ' customs declarations and was paid ' + toString(toInteger(paid)) + ' XTS in ' + toString(size(ps)) + ' bank payments'
            WHEN goods > 0
            THEN 'shipped it goods worth ' + toString(toInteger(goods)) + ' XTS in ' + toString(size(ds)) + ' customs declarations'
            ELSE 'was paid ' + toString(toInteger(paid)) + ' XTS by it in ' + toString(size(ps)) + ' bank payments' END +
       ', but ' + t.label + ' declares no related party' AS why,
       [o.sourcePk, f.id] + ds + ps AS refs
