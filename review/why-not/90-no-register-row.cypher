// A "why not" reason (step 4zt part 4): what in the case copy argues against an agent's guess. One file per reason,
// run in file-name order by tracelink/review.py why_not and web/src/relate/review.ts whyNot; each row is one line the
// officer reads. No row = the reason does not apply. Params: $kind ('same' or 'link'), $type (the link type, null
// for 'same'), $a, $b (the two records' ids), $an, $bn (their names as the guess gives them, else the ids).
// A directs or owns part of b: no register row says so.
WITH $kind AS kind
WHERE kind = 'link' AND $type IN ['DIRECTS', 'OWNS']
RETURN 'No register row says ' + $an + CASE $type WHEN 'DIRECTS' THEN ' directs ' ELSE ' owns part of ' END + $bn + '.' AS line
