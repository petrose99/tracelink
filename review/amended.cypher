// The amendments that supersede any of the given records (step rc1). $keys: the records sealed cases rested on (a
// record's id, or a register row's sourcePk). Runs on the office store, where amendments arrive as a later batch:
// each is an (:Amendment) event naming the record it supersedes, the new record's key and the date it arrived.
MATCH (a:Amendment)
WHERE a.supersedes IN $keys
RETURN a.id AS id, a.kind AS kind, a.on AS on, a.source AS source, a.record AS record, a.label AS label,
       a.supersedes AS supersedes, a.replacement AS replacement, a.what AS what, a.change AS change
ORDER BY a.on, a.id
