// What a guess would change (step 4zt part 2). Runs on the throwaway graph where the guess was made real
// (tracelink/guesses.py what_if, web/src/relate/guesses.ts whatIf): the nine checks' findings on the case copy as it is
// are written there as (:Finding {side: 'before'}), the findings with the guess made real as (:Finding {side: 'after'}).
// A finding is on both sides when its check and its set of firms are the same. $ref: the case firm (counts its findings).
MATCH (f:Finding)
OPTIONAL MATCH (o:Finding {check: f.check, key: f.key}) WHERE o.side <> f.side
WITH f, count(o) AS kept ORDER BY f.seq
WITH collect({id: f.id, side: f.side, kept: kept, mine: $ref IN f.members}) AS fs
RETURN [x IN fs WHERE x.side = 'after' AND x.kept = 0 | x.id] AS added,
       [x IN fs WHERE x.side = 'before' AND x.kept = 0 | x.id] AS gone,
       size([x IN fs WHERE x.side = 'before' AND x.mine]) AS before,
       size([x IN fs WHERE x.side = 'after' AND x.mine]) AS after
