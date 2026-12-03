// Which writing rules the agent breaks most, in which procedure, step and part of its output (step 4zs).
// Run it on a case copy: every Brief me and Ask run kept there has its texts and their BREAKS links.
MATCH (p:Procedure)-[:HAS_STEP]->(:Step)<-[:OF_STEP]-(x:StepRun)-[:WROTE]->(t:AgentText)-[:BREAKS]->(r:WritingRule)
RETURN r.key AS rule, r.title AS title, p.name AS procedure, x.step AS step, t.section AS section,
       count(DISTINCT t) AS texts
ORDER BY texts DESC, rule, procedure, section
