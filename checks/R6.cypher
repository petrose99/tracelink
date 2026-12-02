// R6 — Circular flow
// Money goes round a ring of three, four or five bank accounts and comes back to the account it left, each leg at
// least the floor, legs in date order, at most 45 days between legs and 120 days first to last (bank feed). At
// least two of the accounts belong to local firms; one may belong to a party abroad.
CALL {
  MATCH (x1:BankAccount)<-[:PAID_FROM]-(p1:Payment)-[:PAID_TO]->(x2:BankAccount)
  WHERE p1.amount >= $floor AND p1.valueDate >= date($from) AND p1.valueDate <= date($to)
  MATCH (x2)<-[:PAID_FROM]-(p2:Payment)-[:PAID_TO]->(x3:BankAccount)
  WHERE p2.amount >= $floor AND p2.valueDate > p1.valueDate AND duration.inDays(p1.valueDate, p2.valueDate).days <= 45
    AND x3 <> x1 AND x3 <> x2
  MATCH (x3)<-[:PAID_FROM]-(p3:Payment)-[:PAID_TO]->(x4:BankAccount)
  WHERE p3.amount >= $floor AND p3.valueDate > p2.valueDate AND duration.inDays(p2.valueDate, p3.valueDate).days <= 45
    AND duration.inDays(p1.valueDate, p3.valueDate).days <= 120 AND x4 <> x2 AND x4 <> x3
  CALL {
    WITH x1, x4, p3
    WITH x1, x4, p3 WHERE x4 = x1
    RETURN [] AS more, [] AS mxs
    UNION
    WITH x1, x2, x3, x4, p1, p3
    MATCH (x4)<-[:PAID_FROM]-(p4:Payment)-[:PAID_TO]->(x1)
    WHERE x4 <> x1 AND p4.amount >= $floor AND p4.valueDate > p3.valueDate
      AND duration.inDays(p3.valueDate, p4.valueDate).days <= 45 AND duration.inDays(p1.valueDate, p4.valueDate).days <= 120
    RETURN [p4] AS more, [x4] AS mxs
    UNION
    WITH x1, x2, x3, x4, p1, p3
    MATCH (x4)<-[:PAID_FROM]-(p4:Payment)-[:PAID_TO]->(x5:BankAccount)
    WHERE x4 <> x1 AND x5 <> x1 AND x5 <> x2 AND x5 <> x3 AND x5 <> x4 AND p4.amount >= $floor
      AND p4.valueDate > p3.valueDate AND duration.inDays(p3.valueDate, p4.valueDate).days <= 45
    MATCH (x5)<-[:PAID_FROM]-(p5:Payment)-[:PAID_TO]->(x1)
    WHERE p5.amount >= $floor AND p5.valueDate > p4.valueDate
      AND duration.inDays(p4.valueDate, p5.valueDate).days <= 45 AND duration.inDays(p1.valueDate, p5.valueDate).days <= 120
    RETURN [p4, p5] AS more, [x4, x5] AS mxs
  }
  RETURN [x1, x2, x3] + mxs AS xs, [p1, p2, p3] + more AS ps
}
WITH xs, ps, ps[0].amount AS value
UNWIND xs AS x
OPTIONAL MATCH (h)-[:HOLDS]->(x)
WITH xs, ps, value, collect({x: x, h: h}) AS hs
WITH ps, value, [y IN hs | coalesce(y.h.label, 'an account') + CASE WHEN y.h:ForeignParty THEN ' (abroad)' ELSE '' END] AS names,
     [y IN hs WHERE y.h:Taxpayer | y.h.id] AS locals, size([y IN hs WHERE NOT y.h:Taxpayer]) AS away
WHERE size(locals) >= 2 AND away <= 1 AND size(locals) + away = size(ps)
RETURN locals AS members, value,
       'Money went round ' + reduce(s = '', n IN names | s + n + ' -> ') + names[0] + ' in ' +
       toString(duration.inDays(ps[0].valueDate, ps[size(ps) - 1].valueDate).days) + ' days: ' +
       reduce(s = '', i IN range(0, size(ps) - 1) | s + CASE WHEN i = 0 THEN '' WHEN i = size(ps) - 1 THEN ' and ' ELSE ', ' END +
              toString(toInteger(ps[i].amount))) + ' XTS' AS why,
       [p IN ps | p.id] AS refs
