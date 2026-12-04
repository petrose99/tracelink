// The firm to open for the record-linkage demo (step 4zu part 4): the strongest match above the linkage run's own
// cutoff between two people, and the firm the first of them directs. Read on the office store when the worklist is
// built; nothing planted is read.
MATCH (run:LinkageRun)
MATCH (a:Person)-[m:MAY_BE_SAME]->(b:Person)
WHERE m.weight >= run.cutoff
MATCH (a)-[:DIRECTS]->(t:Taxpayer)
RETURN t.id AS firm, a.id AS a, b.id AS b, a.label AS aName, m.bWritten AS bWritten, m.weight AS weight
ORDER BY weight DESC, a, t.id
LIMIT 1
