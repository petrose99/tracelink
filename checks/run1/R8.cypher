// R8 — New firm takes over from one that stopped filing with tax unpaid
// An older firm's last return is followed within 6 months by the registration of a newer firm that shares its
// director, address or bank account, and the older firm's ledger shows at least the floor assessed and not paid.
MATCH (old:Taxpayer)-[s:SHARES_DIRECTOR|SHARES_ADDRESS|SHARES_ACCOUNT]-(new:Taxpayer)
WHERE new.regDate > old.regDate AND s.knownShared IS NULL
MATCH (old)-[:FILED]->(r:Return)
WITH old, new, s, max(r.filedAt) AS last
WHERE new.regDate >= last AND duration.inDays(last, new.regDate).days <= 183
MATCH (l:LedgerEntry)-[:CHARGED_TO]->(old)
WITH old, new, s, last, sum(l.assessed - l.paid) AS owed, collect(l.id) AS ls
WHERE owed >= $floor
MATCH (old)-[:FILED]->(lr:Return) WHERE lr.filedAt = last
WITH old, new, s, last, owed, ls, collect(lr.id) AS lrs
RETURN [old.id, new.id] AS members, owed AS value,
       old.label + ' filed its last return on ' + toString(last) + ' leaving ' + toString(toInteger(owed)) +
       ' XTS unpaid; ' + new.label + ' was registered on ' + toString(new.regDate) + ' and shares its ' +
       CASE type(s) WHEN 'SHARES_DIRECTOR' THEN 'director' WHEN 'SHARES_ADDRESS' THEN 'address' ELSE 'bank account' END AS why,
       s.evidenceIds + ls + lrs AS refs
