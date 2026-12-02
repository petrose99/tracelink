// R9 — Paid far more than the customs value for the same goods
// What an importer paid a foreign supplier in the window (bank feed, with or without the invoice number on the
// payment) is at least 20% more than the customs value of the goods that supplier sent it in the window (customs),
// and the excess is at least the floor.
MATCH (t:Taxpayer)<-[:IMPORTED_BY]-(d:Declaration)-[:SUPPLIED_BY]->(f:ForeignParty)
WHERE d.dateRegistered >= date($from) AND d.dateRegistered <= date($to)
WITH t, f, sum(d.customsValue) AS cv, collect(d) AS ds
MATCH (t)-[:HOLDS]->(:BankAccount)<-[:PAID_FROM]-(p:Payment)-[:PAID_TO]->(:BankAccount)<-[:HOLDS]-(f)
WHERE p.valueDate >= date($from) AND p.valueDate <= date($to)
WITH t, f, cv, ds, sum(p.amount) AS paid, collect(p) AS ps
WHERE paid >= 1.2 * cv AND paid - cv >= $floor
WITH t, f, cv, ds, paid, ps,
     size([p IN ps WHERE any(d IN ds WHERE d.invoiceNumber IS NOT NULL AND p.remittanceInfo = 'INV ' + d.invoiceNumber)]) AS quoted
OPTIONAL MATCH (i:Invoice)-[:BILLED_TO]->(t) WHERE i.invoiceNumber IN [d IN ds | d.invoiceNumber]
WITH t, f, cv, ds, paid, ps, quoted, collect(i.id) AS is
RETURN [t.id] AS members, paid - cv AS value,
       t.label + ' declared goods from ' + f.label + ' worth ' + toString(toInteger(cv)) + ' XTS at customs but paid ' +
       f.label + ' ' + toString(toInteger(paid)) + ' XTS in ' + toString(size(ps)) + ' bank payments (' +
       CASE WHEN quoted = size(ps) THEN 'each quoting an invoice number on the customs entries'
            WHEN quoted = 0 THEN 'none quoting an invoice number on the customs entries'
            ELSE toString(quoted) + ' quoting an invoice number on the customs entries' END +
       '): ' + toString(toInteger((paid - cv) / cv * 100)) + '% more' AS why,
       [d IN ds | d.id] + [p IN ps | p.id] + is AS refs
