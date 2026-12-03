// Every rejection in the office's review file, oldest first: what the server carries into a case copy before the agent
// proposes (step 4zt part 3).
MATCH (a)-[r:NOT_SAME|NOT_LINKED]->(b)
RETURN CASE type(r) WHEN 'NOT_SAME' THEN 'same' ELSE 'link' END AS kind, r.type AS type, a.id AS a, b.id AS b,
       r.case AS case, r.at AS at, r.reason AS reason, r.officer AS officer, r.guessId AS guessId, r.seq AS seq
ORDER BY r.seq
