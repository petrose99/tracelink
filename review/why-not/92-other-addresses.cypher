// A "why not" reason (step 4zt part 4): what in the case copy argues against an agent's guess. One file per reason,
// run in file-name order by tracelink/review.py why_not and web/src/relate/review.ts whyNot; each row is one line the
// officer reads. No row = the reason does not apply. Params: $kind ('same' or 'link'), $type (the link type, null
// for 'same'), $a, $b (the two records' ids), $an, $bn (their names as the guess gives them, else the ids).
// A person said to direct or own a firm: the firms they do direct are at other addresses.
MATCH (a {id: $a})
WHERE $kind = 'link' AND $type IN ['DIRECTS', 'OWNS'] AND 'Person' IN labels(a)
OPTIONAL MATCH (a)-[:DIRECTS]->(:Taxpayer)-[:LOCATED_AT]->(x)
WITH toString(x.label) AS v ORDER BY v
WITH collect(DISTINCT v) AS xa
OPTIONAL MATCH ({id: $b})-[:LOCATED_AT]->(y)
WITH xa, toString(y.label) AS v ORDER BY v
WITH xa, collect(DISTINCT v) AS xb
WHERE size(xa) > 0 AND size(xb) > 0 AND none(v IN xa WHERE v IN xb)
RETURN $an + "'s firms are at other addresses than " + $bn + ' (' + reduce(s = head(xa), v IN tail(xa) | s + ', ' + v) + ' / ' + reduce(s = head(xb), v IN tail(xb) | s + ', ' + v) + ').' AS line
