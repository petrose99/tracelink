// Moves the Brief me procedure allows that no run kept in this case copy has taken yet.
// A move is a NEXT (file order) or a ROUTES_TO (a router's route, or a model step's way out when it fails).
// $procedure: 'brief', $version: 1
MATCH (p:Procedure {name: $procedure, version: $version})-[:HAS_STEP]->(a:Step)-[m:NEXT|ROUTES_TO]->(b:Step)
WHERE NOT EXISTS { MATCH (x:StepRun)-[:OF_STEP]->(a), (x)-[:THEN]->(y:StepRun)-[:OF_STEP]->(b) }
RETURN a.name AS from, type(m) AS move, m.when AS when, b.name AS to
ORDER BY from, to
