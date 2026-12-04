// A "why not" reason (step 4zt part 4): what in the case copy argues against an agent's guess. One file per reason,
// run in file-name order by tracelink/review.py why_not and web/src/relate/review.ts whyNot; each row is one line the
// officer reads. No row = the reason does not apply. Params: $kind ('same' or 'link'), $type (the link type, null
// for 'same'), $a, $b (the two records' ids), $an, $bn (their names as the guess gives them, else the ids).
// Two foreign parties said to be one: they are in different countries.
MATCH (a {id: $a}), (b {id: $b})
WHERE $kind = 'same' AND 'ForeignParty' IN labels(a) AND 'ForeignParty' IN labels(b)
  AND NOT ('Taxpayer' IN labels(a) AND 'Taxpayer' IN labels(b))
  AND NOT ('Person' IN labels(a) AND 'Person' IN labels(b))
  AND a.country IS NOT NULL AND a.country <> '' AND b.country IS NOT NULL AND b.country <> '' AND a.country <> b.country
RETURN 'Different countries: ' + toString(a.country) + ' / ' + toString(b.country) + '.' AS line
