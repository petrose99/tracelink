// A "why not" reason (step 4zt part 4): what in the case copy argues against an agent's guess. One file per reason,
// run in file-name order by tracelink/review.py why_not and web/src/relate/review.ts whyNot; each row is one line the
// officer reads. No row = the reason does not apply. Params: $kind ('same' or 'link'), $type (the link type, null
// for 'same'), $a, $b (the two records' ids), $an, $bn (their names as the guess gives them, else the ids).
// Someone said to hold an account: the bank's registry names its holder.
OPTIONAL MATCH (x)-[:HOLDS]->({id: $b})
WITH toString(x.label) AS v ORDER BY v
WITH collect(DISTINCT v) AS xa
WHERE $kind = 'link' AND $type = 'HOLDS' AND size(xa) > 0
RETURN "The bank's registry lists " + reduce(s = head(xa), v IN tail(xa) | s + ', ' + v) + ' as the holder of ' + $b + '.' AS line
