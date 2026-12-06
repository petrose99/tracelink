// Record-linkage matches an officer has ruled out (step 4zu part 5): every MAY_BE_SAME between two entries of the same
// kind that a NOT_SAME link cuts (a rejection carried into the copy from the review file), with the officer's own
// reason and date. matches.cypher leaves these out; the case page names them in one fold so the officer knows why a
// pair is missing. Listed whatever their weight: a ruling holds below the cutoff too.
MATCH (a)-[m:MAY_BE_SAME]->(b)
WHERE labels(a)[0] = labels(b)[0]
  AND labels(a)[0] IN ['Person', 'Taxpayer', 'ForeignParty']
MATCH (a)-[x:NOT_SAME]-(b)
WITH a, b, m, x ORDER BY x.seq
WITH a, b, m, head(collect(x)) AS x
RETURN a.id AS a, b.id AS b, labels(a)[0] AS kind, coalesce(m.aWritten, a.label) AS aName,
       coalesce(m.bWritten, b.label) AS bName, x.reason AS reason, x.at AS at, x.case AS case
ORDER BY at, a, b
