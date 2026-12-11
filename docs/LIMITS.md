# What a flag does not tell you

A flag is a question, not a finding. Tracelink puts a firm on the worklist because the records the office already
holds link it to another firm in a way neither declared. It does not say the firm owes tax, and it does not say a
firm without a flag is clean. This page says what the numbers show, what they cannot show, and what to do in the two
situations where the checks are wrong.

## What the numbers show

- **Someone else's schemes are found where a check looks.** In two blind runs, a separate AI session that never saw
  the checks planted 100 schemes and 100 lawful lookalikes each ([BLIND-RESULTS.md](BLIND-RESULTS.md)). Run 1, before the fixes:
  55 caught, 9 lookalikes questioned. Run 2, fresh plants after the fixes: 58 caught, 3 lookalikes questioned, 1
  ordinary firm questioned. The misses are shapes no check looks at (an address written different ways, a foreign
  owner one step up, three importers at one price, split invoices), each explained in plain words.
- **The self-planted cases are found.** In 40 made-up economies of 2,000 firms each, the nine checks raised all 360
  self-planted arrangements as cases, each with the records behind it. This is a self-test: the same authors wrote
  the plants and the checks.
- **Lawful firms in the background we built are mostly left alone.** The same economies hold 360 lookalikes (firms
  that look linked but declared the link, or differ in the one detail a check turns on) and 78,720 ordinary firms.
  No lookalike was flagged; 2 ordinary firms were, both by R4: two different people whose names are one letter apart.
- **The usual audit pick would not have reached them.** Choosing the same number of firms (16 in each economy) by largest
  turnover or largest claims reached none of the 360 self-planted arrangements; sector rotation reached 5 and a random draw
  8 ([SELF-TEST.md](SELF-TEST.md#would-the-usual-audit-pick-have-found-them)). On blind run 2's plants, the largest-turnover pick reached
  12 of 100 schemes. Reaching one firm is not finding the link: an audit of one firm's own books does not show a link
  it left off its return.

## What the numbers cannot show

- **Accuracy on a real register.** The background economy was written by a script, and it was written lawful: groups
  declare each other, big importers of the same goods use different agents, single payments between strangers stay
  under the floor. Real firms are messier. On a real register some lawful firms will be flagged, and some arrangements
  will not be.
- **Anything the records do not hold.** The checks see only links that a record shows: a director in the company
  register, an address, a bank account, a customs agent, a payment. Family ties, friendships and side agreements are
  in no record, so no check can see them.
- **Links outside the case copy.** The nine checks run on the whole office store, so the copy's limits do not narrow what they see. The case
  copy is a working slice: the firm two steps out, the records Brief me's office reads pull in, and the entries a
  possible same-entry match reaches with their firms. A link that none of these reaches is not in the copy. The case
  page says how many records the office added or changed since the copy, and "Pull them in" brings them in.
- **Reads that still use the demo file.** With the office server running, the worklist, Explore, the Cypher box,
  Brief me's office reads, the check before an officer's decision, "Get changes" and the MCP server all read it. Four
  reads still go to `data/demo.rl`: the case page's drawing and record list, "Check the brief's sources", the
  agent's reads on a case with no copy yet, and the node count in the status line. They give the same answers only
  because the server uses the office store only when it holds the same world as the file (equal node and link
  counts). In an office there is no demo file, so the first three should read the case copy and the last the office
  store.
- **Two entries, maybe one.** The scores for possible same-entry pairs come from the generated world, without
  labels, and the model compares only names, addresses, directors and countries. In its blind run it joined 44 of 124
  planted groups and none of the bank spellings of a party abroad ([LINKAGE.md](LINKAGE.md#the-blind-test)). A pair
  below the cutoff is not shown as a suggestion; the officer's accept and reject are the only labels.
- **Who is working.** The "Working as" switch in the header is a demo: anyone at the computer can play the analyst or
  the officer, and the server takes the page's word for it. A real office signs people in and takes the role from the
  sign-in.
- **Intent.** Two firms sharing a director is lawful. What the check asks is why the link was left off the return.

## Example 1: a lawful pair the checks would question

Cobalt Foods (NV-T-069) and Gale Hardware (NV-T-070) are two ordinary firms with their own directors, addresses and
bank accounts. Both buy steel racking (HS 7308.90) from Northgate Metals abroad at its list price of 2,350 XTS a rack,
and both clear it through Portside Clearing, the agent most importers at the port use.

Check R3 flags them: *"Cobalt Foods and Gale Hardware both import HS 7308.90 from Northgate Metals through Portside
Clearing at 2,350.0 and 2,350.0 XTS a unit (246,750 XTS in all)"*. R3 is there because importers that buy the same goods from one supplier, through one agent, at one price may be one
business, or related. Here the records look exactly like that, and the check cannot tell the two apart.

**What to do.** Before writing to either firm, look for the ordinary explanation the records can confirm:

1. Does the supplier sell at a published price? If other importers of the same goods pay the same, the matching
   price is the market's, not the pair's.
2. Does the agent clear for many importers of this supplier? One agent at a busy port is not a link.
3. Do the firms share anything else (director, address, bank account, payments to each other)? In this example
   nothing: close the case with that reason noted.

R3 now asks the first question itself: when a third importer pays that supplier the same price for the same goods,
it treats the price as the supplier's list price and stays quiet. With only two buyers, as here, it still fires. The
cost, seen in blind run 2: a real group of three or more importers at one price is left alone too, and one small
third buyer can hide a pair.

If the answers stay unclear, the information request asks each firm for its purchase orders and the supplier's price
list, not for an explanation of a relationship it may not have.

## Example 2: a planted arrangement the checks miss when one fact changes

Rosa Lima (NV-P-047) directs both Elm Minerals (NV-T-047) and Zephyr Pharma (NV-T-048). The two paid each other
278,722 XTS in six bank payments marked "Goods supplied", and neither return declares the other. Check R4 flags them.

Now change one fact: the company register names Rosa's brother, Tomas Lima, as the director of Zephyr Pharma instead
of Rosa. The money, the payments and the returns are exactly the same. **No check fires.** No record says that Rosa
and Tomas are family, so to the graph they are two strangers, and two firms with different directors paying each other
is ordinary trade.

**What to do.** The checks are a list of questions worth asking, not a list of every firm worth asking about:

1. Keep the usual sources of cases (tip-offs, risk scores, audits of the firm's own books) alongside the worklist.
2. When a case is open, look at the firm's largest counterparties by hand (the graph page: open the firm, expand
   its payments). A large, regular flow to one domestic firm that is not declared related is worth a question even
   without a shared director.
3. When a firm's director changes to someone with the same family name, note it: the register shows the change,
   even if the checks do not read it as a link.

## Try it

Both examples are built from the demo world in memory (the demo store is not changed):

```sh
python -m world.limits
```

```text
1. Lawful pair: Cobalt Foods (NV-T-069) and Gale Hardware (NV-T-070)
   R3 fires: Cobalt Foods and Gale Hardware both import HS 7308.90 from Northgate Metals through Portside Clearing at 2,350.0 and 2,350.0 XTS a unit (246,750 XTS in all)
2. Changed director: Elm Minerals (NV-T-047) and Zephyr Pharma (NV-T-048)
   with Rosa Lima directing both: R4 fires
   with Tomas Lima directing Zephyr Pharma: no check fires
```

`tests/test_limits.py` runs both and fails if either example stops behaving as written here.
