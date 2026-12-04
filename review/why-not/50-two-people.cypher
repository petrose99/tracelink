// A "why not" reason (step 4zt part 4): what in the case copy argues against an agent's guess. One file per reason,
// run in file-name order by tracelink/review.py why_not and web/src/relate/review.ts whyNot; each row is one line the
// officer reads. No row = the reason does not apply. Params: $kind ('same' or 'link'), $type (the link type, null
// for 'same'), $a, $b (the two records' ids), $an, $bn (their names as the guess gives them, else the ids).
// Two people said to be one: the register keeps them as two.
MATCH (a {id: $a}), (b {id: $b})
WHERE $kind = 'same' AND 'Person' IN labels(a) AND 'Person' IN labels(b)
  AND NOT ('Taxpayer' IN labels(a) AND 'Taxpayer' IN labels(b))
RETURN 'The register keeps them as two people (' + $a + ', ' + $b + ').' AS line
