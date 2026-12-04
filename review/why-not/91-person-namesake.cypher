// A "why not" reason (step 4zt part 4): what in the case copy argues against an agent's guess. One file per reason,
// run in file-name order by tracelink/review.py why_not and web/src/relate/review.ts whyNot; each row is one line the
// officer reads. No row = the reason does not apply. Params: $kind ('same' or 'link'), $type (the link type, null
// for 'same'), $a, $b (the two records' ids), $an, $bn (their names as the guess gives them, else the ids).
// A person said to direct or own a firm: other people in the copy have the same name.
MATCH (a {id: $a})
WHERE $kind = 'link' AND $type IN ['DIRECTS', 'OWNS'] AND 'Person' IN labels(a)
OPTIONAL MATCH (p:Person) WHERE p.label = $an AND p.id <> $a
WITH count(p) AS n
WHERE n > 0
RETURN toString(n) + ' other ' + CASE WHEN n = 1 THEN 'person' ELSE 'people' END + ' in the copy ' +
       CASE WHEN n = 1 THEN 'is' ELSE 'are' END + ' also called ' + $an + ': a namesake is possible.' AS line
