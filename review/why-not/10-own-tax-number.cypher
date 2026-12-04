// A "why not" reason (step 4zt part 4): what in the case copy argues against an agent's guess. One file per reason,
// run in file-name order by tracelink/review.py why_not and web/src/relate/review.ts whyNot; each row is one line the
// officer reads. No row = the reason does not apply. Params: $kind ('same' or 'link'), $type (the link type, null
// for 'same'), $a, $b (the two records' ids), $an, $bn (their names as the guess gives them, else the ids).
// Two firms said to be one: each has its own tax number, and files its own returns.
MATCH (a {id: $a}), (b {id: $b})
WHERE $kind = 'same' AND 'Taxpayer' IN labels(a) AND 'Taxpayer' IN labels(b)
OPTIONAL MATCH (a)-[:FILED]->(ra)
WITH a, b, count(ra) AS ra
OPTIONAL MATCH (b)-[:FILED]->(rb)
WITH ra, count(rb) AS rb
RETURN 'Each has its own tax number (' + $a + ', ' + $b + ')' +
       CASE WHEN ra > 0 AND rb > 0 THEN ' and files its own returns (' + toString(ra) + ' and ' + toString(rb) + ' in the copy).'
            ELSE '.' END AS line
