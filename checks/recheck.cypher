// Re-check a sealed case file (step 4zt part 2c). Runs on a throwaway graph (tracelink/verify_case.py compare) that
// holds the officer's sealed result as (:Finding {side: 'officer'}) and this run's findings on the same case file as
// (:Finding {side: 'now'}). A finding is the same one on both sides when its check and its firms (key) are the same.
// One row per difference, in order: officer's findings not found now, findings not in the officer's result, then
// for a finding on both sides each field (value, why) that changed and the records cited on one side only.
MATCH (f:Finding)
OPTIONAL MATCH (o:Finding {check: f.check, key: f.key}) WHERE o.side <> f.side
WITH f, o
WHERE o IS NULL OR f.side = 'officer'
WITH f, o,
     CASE WHEN o IS NULL THEN [] ELSE
       [x IN [['value', f.value, o.value], ['why', f.why, o.why]]
        WHERE NOT (x[1] = x[2] OR (x[1] IS NULL AND x[2] IS NULL)) | x[0]] END AS fields,
     CASE WHEN o IS NULL THEN [] ELSE [r IN f.refs WHERE NOT r IN o.refs] END AS uncited,
     CASE WHEN o IS NULL THEN [] ELSE [r IN o.refs WHERE NOT r IN f.refs] END AS cited
WITH f, o, fields, uncited, cited,
     CASE WHEN o IS NOT NULL THEN 2 WHEN f.side = 'officer' THEN 0 ELSE 1 END AS rank
WHERE o IS NULL OR size(fields) > 0 OR size(uncited) > 0 OR size(cited) > 0
RETURN CASE rank WHEN 0 THEN 'gone' WHEN 1 THEN 'new' ELSE 'changed' END AS what,
       f.id AS finding, o.id AS now, fields, uncited, cited
ORDER BY rank, f.check, f.key
