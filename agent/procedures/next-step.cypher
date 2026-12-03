// Which step may come next (step 4zt). The runtime (agent/runtime.py walk) asks this after every step; the YAML
// procedure file only seeds the graph (agent/trace.py write_procedure), so the moves a run can take are these links.
// $procedure: 'procedure:brief@1'  $step: the step that just ran
// $failed: true when a model step gave no usable answer   $value: a router's value (null otherwise)
// A step that ran takes its NEXT link; a failed model step its ROUTES_TO {when: 'model failed'}; a router the route
// whose `when` is its value, else its 'else' route. No row: the run may not go on (an end step, or no route).
MATCH (:Procedure {id: $procedure})-[:HAS_STEP]->(a:Step {name: $step})-[m:NEXT|ROUTES_TO]->(b:Step)
WHERE ($failed AND m.when = 'model failed')
   OR (NOT $failed AND a.kind <> 'router' AND type(m) = 'NEXT')
   OR (NOT $failed AND a.kind = 'router' AND m.when IN [$value, 'else'])
RETURN b.name AS to, type(m) AS move, m.when AS when
ORDER BY CASE WHEN m.when = $value THEN 0 ELSE 1 END
LIMIT 1
