// The case copy's records as a brief sees them: every node and link except the agent's own work (runs, steps, texts,
// writing rules, guesses, settings). Brief me shows its last brief again while these rows are unchanged (step 4zm).
MATCH (n)
WHERE NOT any(l IN labels(n) WHERE l IN $skip)
OPTIONAL MATCH (n)-[r]->(m)
WHERE NOT any(l IN labels(m) WHERE l IN $skip)
RETURN n.id AS id, labels(n) AS labels, properties(n) AS props,
       collect(CASE WHEN r IS NULL THEN null ELSE [type(r), m.id, properties(r)] END) AS out
ORDER BY id
