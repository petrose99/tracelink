"""Blind record-linkage run 1 (docs/BLIND-TEST.md, "Blind record-linkage run 1"): build the blind worlds with a
fresh planter's register mess, seal the key, then score them once with the frozen settings (`linkage-1`).

    python -m world.blind.linkage_grade build --key /tmp/linkage-key.json          # prints the key's sha256
    python -m world.blind.linkage_grade score --key /tmp/linkage-key.json --json results/blind-linkage.json

A world is: the ordinary economy for the seed (`build(seed, 2000)`), a home address for every person on the register
(`world.homes.add_homes`), then the planter's `plant(w, seed)`, which returns the answer key for that world. The
worlds are rebuilt from their seeds for scoring (the build is seeded), so nothing but the key is stored. The key
never goes in the repository; only its sha256 (results/blind-linkage-key.sha256) and the result do.

The key is a list of groups, each {"group": id, "kind": "same" | "different", "entity": "Person" | "Taxpayer" |
"ForeignParty", "ids": [...], "mess": short word for the kind of mess, "note": plain words}. A "same" group is
entries for one person, firm or party abroad (for a party abroad: its payments-register entry and the bank accounts
abroad whose written name stands for it). A "different" group is entries that look alike and are not the same.
"""

import argparse
import hashlib
import importlib
import itertools
import json
import pathlib
import time

SEEDS = [401, 402, 403, 404, 405]
FIRMS = 2000
PLANTER = "world.blind.plants_linkage_a"


def blind_world(seed, firms=FIRMS, planter=PLANTER):
    from world.generate import build
    from world.homes import add_homes
    w = build(seed, firms)
    add_homes(w, seed)
    key = importlib.import_module(planter).plant(w, seed)
    return w, key


def build_key(key_path, seeds=SEEDS, firms=FIRMS, planter=PLANTER, say=print):
    worlds = []
    for s in seeds:
        t0 = time.perf_counter()
        w, key = blind_world(s, firms, planter)
        worlds.append({"seed": s, "groups": key})
        say(f"seed {s}: {len(w.nodes['Person']):,} people, {len(w.nodes['Taxpayer']):,} firms, {len(key)} groups "
            f"({time.perf_counter() - t0:.0f} s)")
    data = json.dumps({"seeds": seeds, "firms": firms, "planter": planter, "worlds": worlds},
                      indent=1, sort_keys=True).encode()
    pathlib.Path(key_path).write_bytes(data)
    digest = hashlib.sha256(data).hexdigest()
    say(f"key sha256 {digest}")
    return digest


def grade_world(result, groups):
    """Grade one world's frozen-settings result against its key: entries joined means in one entity."""
    ent = {r["id"]: e["id"] for e in result["entities"] for r in e["records"]}
    joined = {}
    for e in result["entities"]:
        if e["size"] > 1:
            joined[e["id"]] = [r["id"] for r in e["records"]]
    weight = {(m["a"], m["b"]): m["weight"] for m in result["pairs"]}
    same_pairs, named = set(), set()
    out = []
    for g in groups:
        ids = list(dict.fromkeys(g["ids"]))
        named.update(ids)
        pairs = [tuple(sorted(p)) for p in itertools.combinations(ids, 2)]
        together = [p for p in pairs if ent.get(p[0]) is not None and ent.get(p[0]) == ent.get(p[1])]
        missing = [i for i in ids if i not in ent]
        if g["kind"] == "same":
            same_pairs.update(pairs)
            outcome = ("joined" if len(together) == len(pairs) else "partly joined" if together else "not joined")
        else:
            outcome = "wrongly joined" if together else "kept apart"
        out.append({"group": g["group"], "kind": g["kind"], "entity": g["entity"], "mess": g.get("mess", ""),
                    "entries": len(ids), "outcome": outcome, "missingEntries": missing,
                    "weights": [weight.get(p) for p in pairs], "note": g.get("note", "")})
    wrong = []      # every pair joined in one entity that no "same" group says is one
    for eid, ids in joined.items():
        for p in itertools.combinations(sorted(ids), 2):
            if p not in same_pairs:
                wrong.append({"pair": list(p), "entity": eid, "weight": weight.get(p),
                              "ordinary": not (set(p) & named)})
    return {"groups": out, "wrongPairs": wrong}


def summarise(graded):
    gs = [g for w in graded for g in w["groups"]]

    def tally(rows):
        same = [g for g in rows if g["kind"] == "same"]
        diff = [g for g in rows if g["kind"] == "different"]
        return {"same": len(same), "joined": sum(g["outcome"] == "joined" for g in same),
                "partlyJoined": sum(g["outcome"] == "partly joined" for g in same),
                "notJoined": sum(g["outcome"] == "not joined" for g in same),
                "different": len(diff), "wronglyJoined": sum(g["outcome"] == "wrongly joined" for g in diff)}

    wrong = [p for w in graded for p in w["wrongPairs"]]
    return {**tally(gs),
            "wrongPairs": len(wrong), "wrongPairsOrdinary": sum(p["ordinary"] for p in wrong),
            "byEntity": {k: tally([g for g in gs if g["entity"] == k]) for k in ("Person", "Taxpayer", "ForeignParty")},
            "byMess": {m: tally([g for g in gs if g["mess"] == m]) for m in sorted({g["mess"] for g in gs})}}


def score(key_path, say=print):
    from world import linkage as LK
    raw = pathlib.Path(key_path).read_bytes()
    key = json.loads(raw)
    graded = []
    for world in key["worlds"]:
        t0 = time.perf_counter()
        w, again = blind_world(world["seed"], key["firms"], key["planter"])
        if json.loads(json.dumps(again, sort_keys=True)) != world["groups"]:
            raise RuntimeError(f"seed {world['seed']}: the rebuilt world does not give the sealed key")
        res = LK.link(w, world["seed"])
        g = grade_world(res, world["groups"])
        g.update(seed=world["seed"], records=res["records"], pairsKept=len(res["pairs"]),
                 pairsAboveCutoff=sum(m["weight"] >= res["cutoff"] for m in res["pairs"]),
                 seconds=round(time.perf_counter() - t0))
        graded.append(g)
        t = summarise([g])
        say(f"seed {world['seed']}: same {t['joined']}/{t['same']} joined ({t['partlyJoined']} partly), different "
            f"{t['wronglyJoined']}/{t['different']} wrongly joined, other wrong pairs {t['wrongPairs']}")
    return {"schema": "tracelink.blind-linkage/1", "settings": LK.SETTINGS_VERSION, "cutoff": LK.CUTOFF,
            "seeds": key["seeds"], "firms": key["firms"], "keySha256": hashlib.sha256(raw).hexdigest(),
            "planter": key["planter"].replace(".", "/") + ".py", "summary": summarise(graded),
            "worlds": [{k: g[k] for k in ("seed", "records", "pairsKept", "pairsAboveCutoff", "seconds", "wrongPairs")}
                       for g in graded],
            "groups": [{"seed": g["seed"], **x} for g in graded for x in g["groups"]]}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Blind record-linkage run: build the key, then score once.")
    ap.add_argument("step", choices=["build", "score"])
    ap.add_argument("--key", required=True, help="the sealed answer key (outside the repository)")
    ap.add_argument("--json", default=None, help="score: write the result here")
    a = ap.parse_args(argv)
    if a.step == "build":
        build_key(a.key)
    else:
        rep = score(a.key)
        print(json.dumps(rep["summary"], indent=1))
        if a.json:
            pathlib.Path(a.json).write_text(json.dumps(rep, indent=1) + "\n")


if __name__ == "__main__":
    main()
