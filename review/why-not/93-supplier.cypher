// A "why not" reason (step 4zt part 4): what in the case copy argues against an agent's guess. One file per reason,
// run in file-name order by tracelink/review.py why_not and web/src/relate/review.ts whyNot; each row is one line the
// officer reads. No row = the reason does not apply. Params: $kind ('same' or 'link'), $type (the link type, null
// for 'same'), $a, $b (the two records' ids), $an, $bn (their names as the guess gives them, else the ids).
// A foreign party said to direct or own a firm: selling to a firm is what any supplier does.
MATCH (a {id: $a})
WHERE $kind = 'link' AND $type IN ['DIRECTS', 'OWNS'] AND 'ForeignParty' IN labels(a)
RETURN 'Selling to a firm is also what an unrelated supplier does' +
       CASE WHEN a.country IS NULL OR a.country = '' THEN '.' ELSE '; ' + $an + ' is abroad (' + toString(a.country) + ').' END AS line
