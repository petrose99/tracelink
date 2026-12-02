// R9 — Paid far more than the customs value for the same goods
// For the same goods (the declaration's invoice number quoted on the bank payment), the importer paid at least
// 20% more than the customs value, and the excess over the window is at least the floor.
MATCH (t:Taxpayer)<-[:IMPORTED_BY]-(d:Declaration)-[:SUPPLIED_BY]->(f:ForeignParty)
WHERE d.invoiceNumber IS NOT NULL AND d.dateRegistered >= date($from) AND d.dateRegistered <= date($to)
MATCH (t)-[:HOLDS]->(:BankAccount)<-[:PAID_FROM]-(p:Payment)
WHERE p.remittanceInfo = 'INV ' + d.invoiceNumber
WITH t, f, d, sum(p.amount) AS paid, collect(p.id) AS ps
WHERE paid >= 1.2 * d.customsValue
OPTIONAL MATCH (i:Invoice {invoiceNumber: d.invoiceNumber})-[:BILLED_TO]->(t)
WITH t, collect({d: d.id, cv: d.customsValue, paid: paid, ps: ps, i: i.id, f: f.label}) AS xs
WITH t, xs, reduce(s = 0.0, x IN xs | s + x.paid - x.cv) AS excess, reduce(s = 0.0, x IN xs | s + x.cv) AS cv
WHERE excess >= $floor
RETURN [t.id] AS members, excess AS value,
       t.label + ' declared goods worth ' + toString(toInteger(cv)) + ' XTS at customs but paid ' + toString(toInteger(cv + excess)) +
       ' XTS for them, quoting the same invoice numbers: ' + toString(toInteger(excess / cv * 100)) + '% more' AS why,
       reduce(r = [], x IN xs | r + [x.d] + x.ps + CASE WHEN x.i IS NULL THEN [] ELSE [x.i] END) AS refs
