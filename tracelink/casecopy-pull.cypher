// The case copy, copied by Relate's own `relate pull` (step 4zx): tracelink/casecopy.py chooses the records ($ids:
// the case firm, two steps out, what record linkage reaches) and Relate copies them out of the office graph server.
// Each statement RETURNs graph elements; Relate keeps one copy of a node that two rows return.
// The chosen records and every link between two of them (a record with no link to another chosen one comes back
// with r and m null).
MATCH (n) WHERE n.id IN $ids
OPTIONAL MATCH (n)-[r]->(m) WHERE m.id IN $ids
RETURN n, r, m;
// The settings that have no id: the checks' window and floor (GraphMeta) and the record-linkage run (LinkageRun).
MATCH (s) WHERE s:GraphMeta OR s:LinkageRun
RETURN s
