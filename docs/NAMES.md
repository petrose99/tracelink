# One firm, many spellings

Customs, the banks and the company register each keep their own copy of a trader's name. In the demo, Pine
Trading's bank keeps it as "PIE TRADING"; customs typed Harbor Packaging as "AHRBOR PACKAGING" on two entries. Type
either into the search on the Graph page and the right taxpayer comes first, with the record that says why.

One Relate full-text index covers every copy (built in `world/generate.py`, queried in `tracelink/names.py`):

```cypher
CREATE FULLTEXT INDEX names FOR (n:Taxpayer|Person|ForeignParty|ClearingAgent|Declaration|BankAccount)
       ON EACH [n.label, n.importerName, n.holderName]
CALL db.index.fulltext.queryNodes('names', 'ahrbor~ AND packaging*') YIELD node, score
```

A spelling counts for a taxpayer only when a record ties it there: the register itself, a customs entry (it quotes the
importer's tax number), or a bank account the bank lists as the taxpayer's (bank records carry no tax
number; an account two parties hold ties its spelling to neither). Two register entries with the same name are never
merged: they come back side by side with the reason ("Same name as NV-P-363, another person on the register. Kept
apart: different person ids, and they share no firm, bank account, address or director."). The agent and the MCP
server have the same search as the tool `find_name`.

On a 600-firm world (`tests/test_names.py`): every misspelt register name is found by its right name, every customs
and bank spelling finds its taxpayer in the first three (the test samples one in five; `TRACELINK_FULL=1` runs
all, and full runs on seeds 7 and 23 missed none), and every pair of namesake directors stays two people.
