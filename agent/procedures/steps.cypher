// The steps of one procedure as the runtime walks them (step 4zt): what each step is given and may set.
// $procedure: 'procedure:brief@1'. The first row (seq 0) is where every run starts.
MATCH (:Procedure {id: $procedure})-[:HAS_STEP]->(s:Step)
RETURN s.name AS name, s.kind AS kind, s.seq AS seq, s.inputs AS inputs, s.outputs AS outputs, s.on AS on
ORDER BY s.seq
