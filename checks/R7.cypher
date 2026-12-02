// R7 — Pass-through
// Money of at least the floor arrives from an account abroad and leaves for an account abroad within 10 days of
// each step, either from the same firm's account or after passing on through one or two more local firms; each
// step passes on 98% or more, so each firm keeps under 2% (bank feed).
MATCH (t:Taxpayer)-[:HOLDS]->(x:BankAccount)
MATCH (pin:Payment)-[:PAID_TO]->(x), (pin)-[:PAID_FROM]->(src:BankAccount)
WHERE src.country <> $home AND pin.amount >= $floor
  AND pin.valueDate >= date($from) AND pin.valueDate <= date($to)
CALL {
  WITH x, pin
  MATCH (pout:Payment)-[:PAID_FROM]->(x), (pout)-[:PAID_TO]->(dst:BankAccount)
  WHERE dst.country <> $home AND pout.valueDate >= pin.valueDate
    AND duration.inDays(pin.valueDate, pout.valueDate).days <= 10
    AND pout.amount >= 0.98 * pin.amount AND pout.amount <= pin.amount
  RETURN [] AS via, [] AS hops, pout
  UNION
  WITH t, x, pin
  MATCH (h1:Payment)-[:PAID_FROM]->(x), (h1)-[:PAID_TO]->(x1:BankAccount)<-[:HOLDS]-(t1:Taxpayer)
  WHERE t1 <> t AND h1.valueDate >= pin.valueDate AND duration.inDays(pin.valueDate, h1.valueDate).days <= 10
    AND h1.amount >= 0.98 * pin.amount AND h1.amount <= pin.amount
  MATCH (pout:Payment)-[:PAID_FROM]->(x1), (pout)-[:PAID_TO]->(dst:BankAccount)
  WHERE dst.country <> $home AND pout.valueDate >= h1.valueDate
    AND duration.inDays(h1.valueDate, pout.valueDate).days <= 10
    AND pout.amount >= 0.98 * h1.amount AND pout.amount <= h1.amount
  RETURN [t1] AS via, [h1] AS hops, pout
  UNION
  WITH t, x, pin
  MATCH (h1:Payment)-[:PAID_FROM]->(x), (h1)-[:PAID_TO]->(x1:BankAccount)<-[:HOLDS]-(t1:Taxpayer)
  WHERE t1 <> t AND h1.valueDate >= pin.valueDate AND duration.inDays(pin.valueDate, h1.valueDate).days <= 10
    AND h1.amount >= 0.98 * pin.amount AND h1.amount <= pin.amount
  MATCH (h2:Payment)-[:PAID_FROM]->(x1), (h2)-[:PAID_TO]->(x2:BankAccount)<-[:HOLDS]-(t2:Taxpayer)
  WHERE t2 <> t AND t2 <> t1 AND h2.valueDate >= h1.valueDate AND duration.inDays(h1.valueDate, h2.valueDate).days <= 10
    AND h2.amount >= 0.98 * h1.amount AND h2.amount <= h1.amount
  MATCH (pout:Payment)-[:PAID_FROM]->(x2), (pout)-[:PAID_TO]->(dst:BankAccount)
  WHERE dst.country <> $home AND pout.valueDate >= h2.valueDate
    AND duration.inDays(h2.valueDate, pout.valueDate).days <= 10
    AND pout.amount >= 0.98 * h2.amount AND pout.amount <= h2.amount
  RETURN [t1, t2] AS via, [h1, h2] AS hops, pout
}
WITH [t] + via AS chain, collect({i: pin.id, h: [q IN hops | q.id], o: pout.id, a: pin.amount, k: pin.amount - pout.amount}) AS legs
WITH chain, legs, reduce(s = 0.0, l IN legs | s + l.a) AS through, reduce(s = 0.0, l IN legs | s + l.k) AS kept
RETURN [c IN chain | c.id] AS members, through AS value,
       chain[0].label + ' received ' + toString(toInteger(through)) + ' XTS from abroad in ' + toString(size(legs)) +
       ' payments and ' +
       CASE WHEN size(chain) = 1 THEN 'sent'
            ELSE 'passed it on through ' + reduce(s = '', c IN chain[1..] | s + CASE WHEN s = '' THEN '' ELSE ' and ' END + c.label) +
                 ', which sent' END +
       ' all but ' + toString(toInteger(kept)) + ' XTS (' + toString(toInteger(kept / through * 1000) / 10.0) +
       '%) abroad again ' + CASE WHEN size(chain) = 1 THEN 'within 10 days' ELSE 'with each step within 10 days' END AS why,
       reduce(r = [], l IN legs | r + [l.i] + l.h + [l.o]) AS refs
