// A "why not" reason (step 4zt part 4): what in the case copy argues against an agent's guess. One file per reason,
// run in file-name order by tracelink/review.py why_not and web/src/relate/review.ts whyNot; each row is one line the
// officer reads. No row = the reason does not apply. Params: $kind ('same' or 'link'), $type (the link type, null
// for 'same'), $a, $b (the two records' ids), $an, $bn (their names as the guess gives them, else the ids).
// Two people said to be one: they direct different firms, none in common.
MATCH (a {id: $a}), (b {id: $b})
WHERE $kind = 'same' AND 'Person' IN labels(a) AND 'Person' IN labels(b)
  AND NOT ('Taxpayer' IN labels(a) AND 'Taxpayer' IN labels(b))
OPTIONAL MATCH (a)-[:DIRECTS]->(x)
WITH b, toString(x.label) AS v ORDER BY v
WITH b, collect(DISTINCT v) AS xa
OPTIONAL MATCH (b)-[:DIRECTS]->(y)
WITH xa, toString(y.label) AS v ORDER BY v
WITH xa, collect(DISTINCT v) AS xb
WHERE size(xa) > 0 AND size(xb) > 0 AND none(v IN xa WHERE v IN xb)
RETURN 'Each directs a different firm: ' + $an + ' directs ' + reduce(s = head(xa), v IN tail(xa) | s + ', ' + v) +
       '; ' + $bn + ' directs ' + reduce(s = head(xb), v IN tail(xb) | s + ', ' + v) + '.' AS line
