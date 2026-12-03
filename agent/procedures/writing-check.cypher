// Writing rules (step 4zs): link each text one agent run wrote to every rule it breaks.
// The rules are (:WritingRule) nodes kept in this case copy, so a re-check uses the same version.
// A hit marks the text for the officer; it never blocks or rewrites it.
MATCH (t:AgentText {run: $run}), (r:WritingRule {version: $version})
WHERE t.body =~ r.pattern
MERGE (t)-[:BREAKS]->(r)
RETURN t.id AS text, t.section AS section, t.index AS index, r.key AS rule, r.title AS title, r.reason AS reason
ORDER BY section, index, rule
