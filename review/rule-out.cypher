// The office's review file, cases/review.rl (step 4zt part 3): every officer rejection, on any case, as a link between
// the two records it is about, written by the server's one review thread when the officer rejects a guess. The records
// are kept here by id only (:Rec); the office store is never written. cases/ledger.jsonl stays as the audit log.
// $rows: {kind, type, a, b, case, at, reason, officer, guessId, seq}.
UNWIND $rows AS r
MERGE (a:Rec {id: r.a})
MERGE (b:Rec {id: r.b})
FOREACH (_ IN CASE WHEN r.kind = 'same' THEN [1] ELSE [] END |
  MERGE (a)-[x:NOT_SAME {guessId: r.guessId}]->(b)
  SET x.case = r.case, x.at = r.at, x.reason = r.reason, x.officer = r.officer, x.seq = r.seq)
FOREACH (_ IN CASE WHEN r.kind = 'link' THEN [1] ELSE [] END |
  MERGE (a)-[x:NOT_LINKED {guessId: r.guessId}]->(b)
  SET x.type = r.type, x.case = r.case, x.at = r.at, x.reason = r.reason, x.officer = r.officer, x.seq = r.seq)
