// Facts totals (step 4zt part 5): every amount a brief line's cited records give, so a number the line states can be
// tested against them (agent/facts.py matches within 1% and words the reason). Read only.
// $ids: the line's cited ids, in order (a source row such as customs:CUS-00035 is listed with the record it names);
// $floor: the checks' money floor. One row per amount, in the order the officer is told about them: totals first
// (all cited payments, customs values, unpaid tax, invoices), then each record's own amounts, the tax account entries,
// what returns report and register rows hold, payments between two parties or into and out of one, what stayed,
// the gap between payments and customs value, value per unit, the office's peer prices (`peer`, read in Python) and
// last the floor. The same amount can come more than once; the first one says what it is.
UNWIND range(0, size($ids) - 1) AS k
WITH k, $ids[k] AS i
OPTIONAL MATCH (n {id: i})
OPTIONAL MATCH (n:Payment)-[:PAID_FROM]->(fa:BankAccount)
OPTIONAL MATCH (n:Payment)-[:PAID_TO]->(ta:BankAccount)
OPTIONAL MATCH (x)-[:HOLDS]->(fa)
OPTIONAL MATCH (y)-[:HOLDS]->(ta)
OPTIONAL MATCH (n)-[rep]->() WHERE any(l IN labels(n) WHERE l ENDS WITH 'Return') AND rep.amount IS NOT NULL
WITH k, i, n, fa, ta, x, y, collect(rep.amount) AS reported
OPTIONAL MATCH ()-[r]->() WHERE n IS NULL AND r.sourcePk = i
WITH k, n, fa, ta, x, y, reported, collect(r) AS rs
WITH k, {
  pay: n:Payment AND fa IS NOT NULL AND ta IS NOT NULL,
  a: coalesce(toFloat(n.amount), 0.0), f: coalesce(x.id, ''), t: coalesce(y.id, ''),
  decl: n:Declaration, cv: toFloat(n.customsValue), uv: toFloat(n.unitValue), units: toFloat(n.units),
  inv: n:Invoice AND n.amount IS NOT NULL, ia: toFloat(n.amount),
  led: n:LedgerEntry, ass: toFloat(n.assessed), pd: toFloat(n.paid),
  reported: [v IN reported | toFloat(v)],
  row: n IS NULL AND size(rs) > 0, ra: CASE WHEN size(rs) > 0 THEN toFloat(head(rs).amount) END,
  peer: CASE WHEN n:Setting AND n.key STARTS WITH 'peer-price:' THEN n.value END
} AS c
ORDER BY k
WITH collect(c) AS cs
WITH cs, [c IN cs WHERE c.pay] AS pay, [c IN cs WHERE c.decl AND c.cv IS NOT NULL | c.cv] AS decl,
     [c IN cs WHERE c.inv | c.ia] AS inv, [c IN cs WHERE c.led] AS led
WITH cs, pay, decl, inv, led,
     [c IN led | coalesce(c.ass, 0.0) - coalesce(c.pd, 0.0)] AS unpaid,
     reduce(s = 0.0, p IN pay | s + p.a) AS paySum,
     reduce(s = 0.0, v IN decl | s + v) AS declSum,
     [c IN cs WHERE c.decl AND c.units IS NOT NULL | c.units] AS units
WITH cs, pay, decl, inv, led, unpaid, paySum, declSum, units, reduce(s = 0.0, v IN unpaid | s + v) AS unpaidSum
WITH
  CASE WHEN size(pay) = 0 THEN [] WHEN size(pay) = 1 THEN [{v: paySum, what: 'one cited payment of'}]
       ELSE [{v: paySum, what: 'the ' + toString(size(pay)) + ' cited payments total'}] END
  + CASE WHEN size(decl) = 0 THEN [] WHEN size(decl) = 1 THEN [{v: declSum, what: 'the cited customs value is'}]
         ELSE [{v: declSum, what: 'the ' + toString(size(decl)) + ' cited customs declarations total'}] END
  + CASE WHEN size(unpaid) > 0 AND unpaidSum > 0 THEN [{v: unpaidSum, what: 'the cited tax account shows unpaid'}]
         ELSE [] END
  + CASE WHEN size(inv) = 0 THEN [] WHEN size(inv) = 1
         THEN [{v: reduce(s = 0.0, v IN inv | s + v), what: 'the cited invoice is for'}]
         ELSE [{v: reduce(s = 0.0, v IN inv | s + v), what: 'the ' + toString(size(inv)) + ' cited invoices total'}] END
  + [p IN pay | {v: p.a, what: 'a cited payment of'}]
  + [v IN decl + [c IN cs WHERE c.decl AND c.uv IS NOT NULL | c.uv] + inv + unpaid | {v: v, what: 'a cited record shows'}]
  + reduce(l = [], c IN led | l + [{v: c.ass, what: 'a cited tax account entry assesses'},
                                   {v: c.pd, what: 'a cited tax account entry shows paid'}])
  + CASE WHEN size(led) > 1 THEN
      [{v: reduce(s = 0.0, c IN led | s + coalesce(c.ass, 0.0)),
        what: 'the ' + toString(size(led)) + ' cited tax account entries assess'},
       {v: reduce(s = 0.0, c IN led | s + coalesce(c.pd, 0.0)),
        what: 'the ' + toString(size(led)) + ' cited tax account entries show paid'}] ELSE [] END
  + reduce(l = [], c IN cs | l + [v IN c.reported | {v: v, what: 'the cited return reports'}]
                                + CASE WHEN c.row THEN [{v: c.ra, what: 'a cited register row shows'}] ELSE [] END)
  // payments between the same two parties (one way, then either way), into one party, out of one party
  + [p IN pay | {v: reduce(s = 0.0, q IN pay | s + CASE WHEN q.f = p.f AND q.t = p.t THEN q.a ELSE 0.0 END),
                 what: 'cited payments total'}]
  + [p IN pay | {v: reduce(s = 0.0, q IN pay | s + CASE WHEN (q.f = p.f AND q.t = p.t) OR (q.f = p.t AND q.t = p.f)
                                                         THEN q.a ELSE 0.0 END), what: 'cited payments total'}]
  + [p IN pay | {v: reduce(s = 0.0, q IN pay | s + CASE WHEN q.t = p.t THEN q.a ELSE 0.0 END), what: 'cited payments total'}]
  + [p IN pay | {v: reduce(s = 0.0, q IN pay | s + CASE WHEN q.f = p.f THEN q.a ELSE 0.0 END), what: 'cited payments total'}]
  // a party that both received and paid: what stayed with it
  + reduce(l = [], p IN pay | l + [z IN [p.f, p.t] WHERE any(q IN pay WHERE q.t = z) AND any(q IN pay WHERE q.f = z) |
      {v: abs(reduce(s = 0.0, q IN pay | s + CASE WHEN q.t = z THEN q.a ELSE 0.0 END)
              - reduce(s = 0.0, q IN pay | s + CASE WHEN q.f = z THEN q.a ELSE 0.0 END)),
       what: 'the cited payments leave a difference of'}])
  + CASE WHEN size(pay) > 0 AND size(decl) > 0 THEN [{v: abs(paySum - declSum), what: 'payments and customs value differ by'}]
         ELSE [] END
  + CASE WHEN size(decl) > 0 AND size(units) = size(decl) AND reduce(s = 0.0, u IN units | s + u) > 0
         THEN [{v: declSum / reduce(s = 0.0, u IN units | s + u), what: "the cited customs entries' value per unit is"}]
         ELSE [] END
  + [c IN cs WHERE c.peer IS NOT NULL | {peer: c.peer}]
  + [{v: toFloat($floor), what: "the checks' money floor is"}] AS out
UNWIND range(0, size(out) - 1) AS seq
RETURN seq, out[seq].v AS value, out[seq].what AS what, out[seq].peer AS peer
