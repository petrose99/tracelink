// Has an officer already ruled this guess out, on any case? (step 4zt part 3)
// An officer's rejection is a link between the two records it is about: (a)-[:NOT_SAME]->(b) for "a is not b",
// (a)-[:NOT_LINKED {type}]->(b) for "a does not direct / own / hold / sit at b". The agent's propose tools run this on
// the case copy before a guess is stored (tracelink/guesses.py check_guess, web/src/relate/guesses.ts checkGuess);
// a row means the guess is refused with the officer's reason. "Same" works either way round; a link only one way.
// $kind: 'same' or 'link'; $type: the link type (null for 'same'); $a, $b: the two records' ids.
MATCH (a {id: $a})-[r:NOT_SAME|NOT_LINKED]-(b {id: $b})
WHERE (type(r) = 'NOT_SAME' AND $kind = 'same')
   OR (type(r) = 'NOT_LINKED' AND $kind = 'link' AND r.type = $type AND startNode(r) = a)
RETURN r.case AS case, r.at AS at, r.reason AS reason, r.officer AS officer, r.guessId AS guessId,
       $kind AS kind, r.type AS type, startNode(r).id AS a, endNode(r).id AS b
ORDER BY r.at DESC, r.seq DESC
LIMIT 1
