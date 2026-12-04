// What the case copy was made of, as one store holds it now: each record among $ids with its properties and its
// links to the other records among $ids (not the officers' rejections, which only a case copy carries). Run on the
// office store and on the case copy with the same ids, it shows the records added or changed in the office since
// the copy was made (step 4zu, part 3c).
MATCH (n)
WHERE n.id IN $ids
OPTIONAL MATCH (n)-[r]->(m)
WHERE m.id IN $ids AND NOT type(r) IN ['NOT_SAME', 'NOT_LINKED']
RETURN n.id AS id, properties(n) AS props,
       collect(CASE WHEN r IS NULL THEN null ELSE [type(r), m.id, properties(r)] END) AS out
ORDER BY id
