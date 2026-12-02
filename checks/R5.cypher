// R5 — Shared address or bank account, trade between them
// Two firms share an address that is not a known shared one (business park, agent's office) or share a bank
// account (registers), and pay each other at least the floor in the window (bank feed).
MATCH (a:Taxpayer)-[s:SHARES_ADDRESS|SHARES_ACCOUNT]->(b:Taxpayer)
WHERE s.knownShared IS NULL
MATCH (a)-[:HOLDS]->(xa:BankAccount), (b)-[:HOLDS]->(xb:BankAccount)
MATCH (pm:Payment)-[:PAID_FROM]->(x1:BankAccount), (pm)-[:PAID_TO]->(x2:BankAccount)
WHERE ((x1 = xa AND x2 = xb) OR (x1 = xb AND x2 = xa)) AND x1 <> x2
  AND pm.valueDate >= date($from) AND pm.valueDate <= date($to)
WITH a, b, s, collect(DISTINCT pm) AS ps
WITH a, b, s, ps, reduce(t = 0.0, q IN ps | t + q.amount) AS trade
WHERE trade >= $floor
OPTIONAL MATCH (ad:Address {id: s.via})
RETURN [a.id, b.id] AS members, trade AS value,
       a.label + ' and ' + b.label + ' share ' +
       CASE type(s) WHEN 'SHARES_ADDRESS' THEN 'the address ' + ad.label ELSE 'bank account ' + s.via END +
       ' and paid each other ' + toString(toInteger(trade)) + ' XTS in ' + toString(size(ps)) + ' bank payments' AS why,
       s.evidenceIds + [q IN ps | q.id] AS refs
