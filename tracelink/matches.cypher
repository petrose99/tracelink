// Record-linkage matches in a case copy (step 4zu part 4): every MAY_BE_SAME between two entries of the same kind
// (two people, two firms, two parties abroad) at or above $cutoff, strongest first. $cutoff is the officer's, set on
// the case page; it changes what is listed, never a record. A pair an officer rejected (a NOT_SAME link, carried
// into the copy from the review file) is cut and not listed. A bank account matched to a party abroad is a different
// question (who holds the account) and is not listed here.
MATCH (a)-[m:MAY_BE_SAME]->(b)
WHERE m.weight >= $cutoff
  AND labels(a)[0] = labels(b)[0]
  AND labels(a)[0] IN ['Person', 'Taxpayer', 'ForeignParty']
  AND NOT EXISTS { MATCH (a)-[:NOT_SAME]-(b) }
RETURN a.id AS a, b.id AS b, labels(a)[0] AS kind, a.label AS aName, b.label AS bName,
       m.aWritten AS aWritten, m.bWritten AS bWritten, m.weight AS weight, m.probability AS probability,
       m.fields AS fields, m.levels AS levels, m.fieldWeights AS fieldWeights, m.evidenceIds AS evidenceIds,
       m.aboveCutoff AS aboveCutoff
ORDER BY weight DESC, a, b
