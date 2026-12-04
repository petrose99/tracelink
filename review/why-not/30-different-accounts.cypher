// A "why not" reason (step 4zt part 4): what in the case copy argues against an agent's guess. One file per reason,
// run in file-name order by tracelink/review.py why_not and web/src/relate/review.ts whyNot; each row is one line the
// officer reads. No row = the reason does not apply. Params: $kind ('same' or 'link'), $type (the link type, null
// for 'same'), $a, $b (the two records' ids), $an, $bn (their names as the guess gives them, else the ids).
// Two firms said to be one: different bank accounts, with none in common.
MATCH (a {id: $a}), (b {id: $b})
WHERE $kind = 'same' AND 'Taxpayer' IN labels(a) AND 'Taxpayer' IN labels(b)
OPTIONAL MATCH (a)-[:HOLDS]->(x)
WITH b, toString(coalesce(x.label, x.id)) AS v ORDER BY v
WITH b, collect(DISTINCT v) AS xa
OPTIONAL MATCH (b)-[:HOLDS]->(y)
WITH xa, toString(coalesce(y.label, y.id)) AS v ORDER BY v
WITH xa, collect(DISTINCT v) AS xb
WHERE size(xa) > 0 AND size(xb) > 0 AND none(v IN xa WHERE v IN xb)
RETURN 'Different bank accounts: ' + reduce(s = head(xa), v IN tail(xa) | s + ', ' + v) + ' / ' + reduce(s = head(xb), v IN tail(xb) | s + ', ' + v) + '.' AS line
