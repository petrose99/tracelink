// R6 — Circular flow
// Money goes A -> B -> C -> A between three different firms' own accounts, each leg at least the floor, legs in
// date order, first to last within 90 days (bank feed).
MATCH (a:Taxpayer)-[:HOLDS]->(xa:BankAccount)<-[:PAID_FROM]-(p1:Payment)-[:PAID_TO]->(xb:BankAccount)<-[:HOLDS]-(b:Taxpayer)
MATCH (xb)<-[:PAID_FROM]-(p2:Payment)-[:PAID_TO]->(xc:BankAccount)<-[:HOLDS]-(c:Taxpayer)
MATCH (xc)<-[:PAID_FROM]-(p3:Payment)-[:PAID_TO]->(xa)
WHERE a <> b AND b <> c AND a <> c
  AND p1.amount >= $floor AND p2.amount >= $floor AND p3.amount >= $floor
  AND p1.valueDate >= date($from) AND p3.valueDate <= date($to)
  AND p1.valueDate < p2.valueDate AND p2.valueDate < p3.valueDate
  AND duration.inDays(p1.valueDate, p3.valueDate).days <= 90
RETURN [a.id, b.id, c.id] AS members, p1.amount AS value,
       'Money went round ' + a.label + ' -> ' + b.label + ' -> ' + c.label + ' -> ' + a.label + ' in ' +
       toString(duration.inDays(p1.valueDate, p3.valueDate).days) + ' days: ' + toString(toInteger(p1.amount)) + ', ' +
       toString(toInteger(p2.amount)) + ' and ' + toString(toInteger(p3.amount)) + ' XTS' AS why,
       [p1.id, p2.id, p3.id] AS refs
