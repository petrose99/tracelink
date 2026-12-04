// A "why not" reason (step 4zt part 4): what in the case copy argues against an agent's guess. One file per reason,
// run in file-name order by tracelink/review.py why_not and web/src/relate/review.ts whyNot; each row is one line the
// officer reads. No row = the reason does not apply. Params: $kind ('same' or 'link'), $type (the link type, null
// for 'same'), $a, $b (the two records' ids), $an, $bn (their names as the guess gives them, else the ids).
// Any two entries said to be one that only share a name: they could be namesakes.
WITH $kind AS kind
WHERE kind = 'same' AND $an = $bn
RETURN 'Same name, different entries: they could be namesakes.' AS line
