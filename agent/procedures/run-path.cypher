// One Brief me run's path, step by step: how long each step took, how many records it read or cited
// (`records`; register rows count too) and how many of those are nodes in this copy (`linked`, the READ links).
// $run: the run's id, e.g. run-20261203T101500-a1b2c3
MATCH (r:AgentRun {id: $run})-[:FIRST]->(f:StepRun)
MATCH (x:StepRun {run: $run})-[:OF_STEP]->(s:Step)
OPTIONAL MATCH (x)-[:READ]->(n)
RETURN x.seq AS seq, x.step AS step, s.kind AS kind, x.ms AS ms, size(x.read) AS records, count(n) AS linked,
       x.summary AS summary
ORDER BY seq
