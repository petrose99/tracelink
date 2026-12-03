// The officers' rejections carried into a case copy (step 4zt part 3): each one becomes a link between the two records
// it is about, when both are in the copy. Run when the agent starts proposing on a case and when the officer rejects a
// guess, so the copy (and its sealed file) holds every ruling about its records. Carrying twice changes nothing: a
// rejection is found again by its guessId. $rows: {kind, type, a, b, case, at, reason, officer, guessId, seq}.
UNWIND $rows AS r
MATCH (a {id: r.a}), (b {id: r.b})
FOREACH (_ IN CASE WHEN r.kind = 'same' THEN [1] ELSE [] END |
  MERGE (a)-[x:NOT_SAME {guessId: r.guessId}]->(b)
  SET x.case = r.case, x.at = r.at, x.reason = r.reason, x.officer = r.officer, x.seq = r.seq)
FOREACH (_ IN CASE WHEN r.kind = 'link' THEN [1] ELSE [] END |
  MERGE (a)-[x:NOT_LINKED {guessId: r.guessId}]->(b)
  SET x.type = r.type, x.case = r.case, x.at = r.at, x.reason = r.reason, x.officer = r.officer, x.seq = r.seq)
