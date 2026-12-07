// Routes between two records (step 4zy): the shortest chains of up to 4 links joining $a and $b, asked of Relate on
// the case copy. Only links made from a record are walked (worked-out links such as SHARES_DIRECTOR, record linkage's
// Entity readings and the officer's own case work are left out), so every step of a route stands on a record.
// tracelink/routes.py folds the chains into routes an officer can read; the browser's worker runs the same text.
MATCH p = SHORTEST 60 (x {id: $a})-[:DIRECTS|OWNS|HOLDS|PAID_FROM|PAID_TO|LOCATED_AT|LIVES_AT|IMPORTED_BY|SUPPLIED_BY|DECLARED_BY|BILLED_TO|FILED|DISCLOSES_RELATED|REPORTS_PAYEE|MAY_BE_SAME]-{1,4}(y {id: $b})
RETURN [n IN nodes(p) | {id: n.id, kinds: labels(n), name: n.label, amount: n.amount,
                         date: toString(coalesce(n.valueDate, n.dateRegistered, n.issueDate, n.filedAt)),
                         period: n.period, tax: n.tax, note: n.remittanceInfo, shared: n.knownShared}] AS nodes,
       [r IN relationships(p) | {type: type(r), from: startNode(r).id, row: r.sourcePk, status: r.status,
                                 since: toString(r.validFrom), share: r.sharePct, levels: r.levels}] AS links
