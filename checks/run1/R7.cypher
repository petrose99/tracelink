// R7 — Pass-through
// A firm's own account receives at least the floor from an account abroad and sends 98% or more of it to an
// account abroad within 10 days (bank feed): it keeps under 2%.
MATCH (t:Taxpayer)-[:HOLDS]->(x:BankAccount)
MATCH (pin:Payment)-[:PAID_TO]->(x), (pin)-[:PAID_FROM]->(src:BankAccount)
WHERE src.country <> $home AND pin.amount >= $floor
  AND pin.valueDate >= date($from) AND pin.valueDate <= date($to)
MATCH (pout:Payment)-[:PAID_FROM]->(x), (pout)-[:PAID_TO]->(dst:BankAccount)
WHERE dst.country <> $home AND pout.valueDate >= pin.valueDate
  AND duration.inDays(pin.valueDate, pout.valueDate).days <= 10
  AND pout.amount >= 0.98 * pin.amount AND pout.amount <= pin.amount
WITH t, collect({i: pin.id, o: pout.id, a: pin.amount, k: pin.amount - pout.amount}) AS legs
WITH t, legs, reduce(s = 0.0, l IN legs | s + l.a) AS through, reduce(s = 0.0, l IN legs | s + l.k) AS kept
RETURN [t.id] AS members, through AS value,
       t.label + ' received ' + toString(toInteger(through)) + ' XTS from abroad in ' + toString(size(legs)) +
       ' payments and sent all but ' + toString(toInteger(kept)) + ' XTS (' + toString(toInteger(kept / through * 1000) / 10.0) +
       '%) abroad again within 10 days' AS why,
       reduce(r = [], l IN legs | r + [l.i, l.o]) AS refs
