// A "why not" reason (step 4zt part 4): what in the case copy argues against an agent's guess. One file per reason,
// run in file-name order by tracelink/review.py why_not and web/src/relate/review.ts whyNot; each row is one line the
// officer reads. No row = the reason does not apply. Params: $kind ('same' or 'link'), $type (the link type, null
// for 'same'), $a, $b (the two records' ids), $an, $bn (their names as the guess gives them, else the ids).
// Two firms said to be one: the register gives them different trades.
MATCH (a {id: $a}), (b {id: $b})
WHERE $kind = 'same' AND 'Taxpayer' IN labels(a) AND 'Taxpayer' IN labels(b)
  AND a.sector IS NOT NULL AND a.sector <> '' AND b.sector IS NOT NULL AND b.sector <> '' AND a.sector <> b.sector
RETURN 'Different trades on the register: ' + toString(a.sector) + ' / ' + toString(b.sector) + '.' AS line
