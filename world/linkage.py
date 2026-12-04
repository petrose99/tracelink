"""Same taxpayer, same person, same party abroad: record linkage over every register entry (step 4zu, part 1).

Real registers hold the same person twice (an initial here, the names swapped there), the same party abroad
under the spelling each bank used, and different people who share a name. This stage compares every entry of a
kind with Splink (MIT licence, DuckDB backend, build-only: requirements-build.txt) and writes down, for each pair
it scores, the match weight and what each field added or took away. Nothing is merged or changed: the pairs are
suggestions an officer decides on.

- Three kinds, one model each: people on the company register; taxpayers on the taxpayer register; parties
  abroad, from the payments register (a key) and from bank accounts abroad that carry only a written name.
- Blocking: only pairs that share a family name, a home address or a firm's first name word, or (abroad) a
  country, are scored.
- Parameters without labels: u from random pairs, m by expectation maximisation; the prior is an assumption
  written down in advance (about 2 in 100 entries are a second entry). Seeded: the same world, the same weights.
- The cutoff is fixed in advance from Splink's own scale, not from the planted duplicates: a pair is suggested
  when Splink's match probability is at least 0.95, a match weight of log2(0.95/0.05) = 4.25 (CUTOFF below).
  Pairs down to FLOOR are kept, so an officer can lower the cutoff on a case and see what comes in.

The planted labels (planted.json "linkage") are read only by the self-test report at the bottom, after the
matches are made, and only for counting. Any number from them is a self-test, not evidence.
"""

import json
import logging
import math
import pathlib
import re

CUTOFF = round(math.log2(0.95 / 0.05), 2)   # 4.25: Splink's own probability 0.95
FLOOR = -2.0                                 # pairs kept below the cutoff, for an officer who lowers it
SETTINGS_VERSION = "linkage-1"

STREET_WORDS = {"rd": "road", "st": "street", "ave": "avenue", "av": "avenue", "ln": "lane", "dr": "drive",
                "cl": "close", "cres": "crescent", "wy": "way", "gr": "grove", "hwy": "highway", "sq": "square"}
LEGAL_WORDS = {"ltd", "limited", "co", "company", "inc", "gmbh", "sa", "pty", "plc", "llc"}


# ---------- cleaning: the usual standardisation, the same for every record ----------
def words(text):
    return re.sub(r"[^a-z0-9 ]+", " ", (text or "").lower()).split()


def person_name(label):
    """Given and family name from a register entry: 'Ama Osei', 'A. Osei', 'Osei, Ama', 'Ama K. Osei'."""
    if "," in label:
        family, given = label.split(",", 1)
        g, f = words(given), words(family)
    else:
        w = words(label)
        g, f = w[:1], w[-1:] if len(w) > 1 else []
    return (g[0] if g else None), (" ".join(f) if f else None)


def address(text):
    """Lower case, no punctuation, the usual street abbreviations written out."""
    return " ".join(STREET_WORDS.get(x, x) for x in words(text)) or None


def firm_name(label):
    """A firm's name without case, punctuation and legal-form words."""
    return " ".join(x for x in words(label) if x not in LEGAL_WORDS) or None


# ---------- records from a world ----------
def records(w):
    """One row per register entry, per kind. Only what the registers hold; no planted label is read."""
    addr = {a["id"]: a["label"] for a in w.nodes["Address"]}
    home, located, directors, holds = {}, {}, {}, {}
    people = {p["id"]: p["label"] for p in w.nodes["Person"]}
    for typ, fl, fid, tl, tid, _ in w.links:
        if typ == "LIVES_AT":
            home[fid] = addr[tid]
        elif typ == "LOCATED_AT":
            located[fid] = addr[tid]
        elif typ == "DIRECTS" and fl == "Person":
            directors.setdefault(tid, []).append(person_name(people[fid])[1])
        elif typ == "HOLDS":
            holds.setdefault(tid, []).append(fid)
    persons = []
    for p in w.nodes["Person"]:
        given, family = person_name(p["label"])
        h = address(home.get(p["id"]))
        persons.append({"unique_id": p["id"], "source": "company-register", "written": p["label"],
                        "given": given, "initial": given[0] if given else None, "family": family, "home": h,
                        "house": h.split()[0] if h and h.split()[0].isdigit() else None})
    firms = []
    for t in w.nodes["Taxpayer"]:
        a = address(located.get(t["id"]))
        n = firm_name(t["label"])
        firms.append({"unique_id": t["id"], "source": "taxpayer-register", "written": t["label"], "name": n,
                      "first_word": n.split()[0] if n else None, "address": a,
                      "directors": sorted({d for d in directors.get(t["id"], []) if d})})
    abroad = []
    for f in w.nodes["ForeignParty"]:
        n = firm_name(f["label"])
        abroad.append({"unique_id": f["id"], "source": "payments-register", "written": f["label"], "name": n,
                       "first_word": n.split()[0] if n else None, "country": f["country"]})
    for b in w.nodes["BankAccount"]:          # accounts abroad with a written name and no holder on record
        if b["country"] != "XN" and b.get("holderName") and b["id"] not in holds:
            n = firm_name(b["holderName"])
            abroad.append({"unique_id": b["id"], "source": "bank", "written": b["holderName"], "name": n,
                           "first_word": n.split()[0] if n else None, "country": b["country"]})
    return {"Person": persons, "Taxpayer": firms, "ForeignParty": abroad}


# ---------- the three models ----------
def level(sql, label, null=False):
    d = {"sql_condition": sql, "label_for_charts": label}
    if null:
        d["is_null_level"] = True
    return d


ELSE = level("ELSE", "all other")

COMPARISONS = {
    "Person": [
        {"output_column_name": "name", "comparison_description": "name", "comparison_levels": [
            level('"family_l" IS NULL OR "family_r" IS NULL', "no family name", null=True),
            level('"family_l" = "family_r" AND "given_l" = "given_r"', "same name"),
            level('"family_l" = "family_r" AND "initial_l" = "initial_r" AND '
                  '(length("given_l") = 1 OR length("given_r") = 1)', "same family name, given name as an initial"),
            level('"family_l" = "family_r"', "same family name, other given name"),
            level('jaro_winkler_similarity("family_l", "family_r") >= 0.9 AND "initial_l" = "initial_r"',
                  "family name close, same initial"),
            ELSE]},
        {"output_column_name": "home", "comparison_description": "home address", "comparison_levels": [
            level('"home_l" IS NULL OR "home_r" IS NULL', "no home address", null=True),
            level('"home_l" = "home_r"', "same home address"),
            level('"house_l" = "house_r" AND jaro_winkler_similarity("home_l", "home_r") >= 0.9',
                  "home address written differently"),
            ELSE]},
    ],
    "Taxpayer": [
        {"output_column_name": "name", "comparison_description": "firm name", "comparison_levels": [
            level('"name_l" IS NULL OR "name_r" IS NULL', "no name", null=True),
            level('"name_l" = "name_r"', "same name"),
            level('jaro_winkler_similarity("name_l", "name_r") >= 0.92', "name close"),
            level('"first_word_l" = "first_word_r"', "same first word"),
            ELSE]},
        {"output_column_name": "address", "comparison_description": "registered address", "comparison_levels": [
            level('"address_l" IS NULL OR "address_r" IS NULL', "no address", null=True),
            level('"address_l" = "address_r"', "same address"),
            level('jaro_winkler_similarity("address_l", "address_r") >= 0.9', "address close"),
            ELSE]},
        {"output_column_name": "directors", "comparison_description": "directors' family names",
         "comparison_levels": [
            level('"directors_l" IS NULL OR "directors_r" IS NULL OR len("directors_l") = 0 OR len("directors_r") = 0',
                  "no directors", null=True),
            level('len(list_intersect("directors_l", "directors_r")) >= 1', "a director's family name in common"),
            ELSE]},
    ],
    "ForeignParty": [
        {"output_column_name": "name", "comparison_description": "name", "comparison_levels": [
            level('"name_l" IS NULL OR "name_r" IS NULL', "no name", null=True),
            level('"name_l" = "name_r"', "same name"),
            level('jaro_winkler_similarity("name_l", "name_r") >= 0.9', "name close"),
            level('"first_word_l" = "first_word_r"', "same first word"),
            ELSE]},
        {"output_column_name": "country", "comparison_description": "country", "comparison_levels": [
            level('"country_l" IS NULL OR "country_r" IS NULL', "no country", null=True),
            level('"country_l" = "country_r"', "same country"),
            ELSE]},
    ],
}

BLOCKING = {   # which pairs are scored at all
    "Person": ['l."family" = r."family"', 'l."home" = r."home"', 'l."house" = r."house" AND l."initial" = r."initial"'],
    "Taxpayer": ['l."first_word" = r."first_word"', 'l."address" = r."address"'],
    "ForeignParty": ['l."country" = r."country"', 'l."first_word" = r."first_word"'],
}
TRAINING = {   # EM blocks: each one leaves the other fields free to learn
    "Person": ['l."family" = r."family"', 'l."home" = r."home"'],
    "Taxpayer": ['l."first_word" = r."first_word"', 'l."address" = r."address"'],
    "ForeignParty": ['l."country" = r."country"', 'l."first_word" = r."first_word"'],
}
DUPLICATE_SHARE = 0.02   # the prior, assumed: about 2 in 100 entries are a second entry for one already there


KNOWN_SHARE = 0.5        # abroad, assumed: half the names banks write on payments abroad are a party on the register


def prior(kind, rows):
    """The share of scored-for-nothing pairs that are the same one, from the assumptions above."""
    if kind == "ForeignParty":            # bank names linked to register entries, never to each other
        n_reg = sum(r["source"] != "bank" for r in rows)
        return min(0.5, KNOWN_SHARE / max(1, n_reg))
    n = len(rows)
    return min(0.5, DUPLICATE_SHARE * n / max(1, n * (n - 1) / 2))


def settings(kind, rows):
    return {"probability_two_random_records_match": prior(kind, rows),
            "link_type": "link_only" if kind == "ForeignParty" else "dedupe_only", "unique_id_column_name": "unique_id",
            "comparisons": COMPARISONS[kind],
            "blocking_rules_to_generate_predictions": [{"blocking_rule": b} for b in BLOCKING[kind]],
            "retain_matching_columns": True, "retain_intermediate_calculation_columns": True,
            "additional_columns_to_retain": ["source", "written"],
            "em_convergence": 0.001, "max_iterations": 25}


def labels(kind):
    """comparison -> gamma value -> level label (the null level is -1; the others count down to 0)."""
    out = {}
    for c in COMPARISONS[kind]:
        rest = [l for l in c["comparison_levels"] if not l.get("is_null_level")]
        out[c["output_column_name"]] = {len(rest) - 1 - i: l["label_for_charts"] for i, l in enumerate(rest)}
        out[c["output_column_name"]][-1] = next(l["label_for_charts"] for l in c["comparison_levels"]
                                                if l.get("is_null_level"))
    return out


def u_from_register(kind, reg):
    """u for each level from pairs known to be different: two entries on the payments register each carry their
    own key. Add-one counts, so a level no pair reached still gets a small chance. Used abroad, where a few bank
    names would otherwise be most of the random pairs that agree."""
    import duckdb
    import pyarrow as pa
    con = duckdb.connect()
    t = pa.Table.from_pylist(reg)
    con.register("reg", t)
    cols = t.column_names
    sel = ", ".join([f'l."{c}" AS "{c}_l"' for c in cols] + [f'r."{c}" AS "{c}_r"' for c in cols])
    con.execute(f"CREATE TABLE pairs AS SELECT {sel} FROM reg l JOIN reg r ON l.unique_id < r.unique_id")
    n = con.execute("SELECT count(*) FROM pairs").fetchone()[0]
    out = []
    for c in COMPARISONS[kind]:
        levels = [dict(l) for l in c["comparison_levels"]]
        rest = [l for l in levels if not l.get("is_null_level")]
        case = " ".join(f"WHEN {l['sql_condition']} THEN {i}" for i, l in enumerate(rest) if l["sql_condition"] != "ELSE")
        counts = dict(con.execute(f"SELECT CASE {case} ELSE {len(rest) - 1} END AS k, count(*) FROM pairs GROUP BY k").fetchall())
        for i, l in enumerate(rest):
            l["u_probability"] = (counts.get(i, 0) + 1) / (n + len(rest))
        out.append({**c, "comparison_levels": levels})
    return out


def score(kind, rows, seed):
    """Splink on one kind's rows: the scored pairs above FLOOR, each with its field-by-field weights."""
    import pyarrow as pa
    from splink import DuckDBAPI, Linker

    logging.getLogger("splink").setLevel(logging.ERROR)
    if len(rows) < 3:
        return []
    db = DuckDBAPI()
    if kind == "ForeignParty":
        bank = [r for r in rows if r["source"] == "bank"]
        reg = [r for r in rows if r["source"] != "bank"]
        if not bank or not reg:
            return []
        table = [db.register(pa.Table.from_pylist(reg), table_name="register_abroad"),
                 db.register(pa.Table.from_pylist(bank), table_name="bank_abroad")]
    else:
        table = db.register(pa.Table.from_pylist(rows), table_name=f"records_{kind.lower()}")
    st = settings(kind, rows)
    if kind == "ForeignParty":
        st["comparisons"] = u_from_register(kind, reg)
    linker = Linker(table, st, log_level=logging.ERROR)
    if kind != "ForeignParty":
        linker.training.estimate_u_using_random_sampling(max_pairs=1e6, seed=seed)
    for b in TRAINING[kind]:
        linker.training.estimate_parameters_using_expectation_maximisation(b, record_sample_proportion=1.0)
    names = labels(kind)
    out = []
    for p in linker.inference.predict(threshold_match_weight=FLOOR).as_pyarrow_table().to_pylist():
        fields = []
        for c in COMPARISONS[kind]:
            col = c["output_column_name"]
            g = p[f"gamma_{col}"]
            fields.append({"field": c["comparison_description"], "level": names[col][g],
                           "weight": round(p[f"mw_{col}"], 2)})
        a, b = sorted([p["unique_id_l"], p["unique_id_r"]])
        side = {p["unique_id_l"]: "l", p["unique_id_r"]: "r"}
        out.append({"kind": kind, "a": a, "b": b,
                    "aWritten": p[f"written_{side[a]}"], "bWritten": p[f"written_{side[b]}"],
                    "aSource": p[f"source_{side[a]}"], "bSource": p[f"source_{side[b]}"],
                    "weight": round(p["match_weight"], 2), "probability": round(p["match_probability"], 4),
                    "prior": round(p["match_weight"] - sum(f["weight"] for f in fields), 2), "fields": fields})
    out.sort(key=lambda m: (-m["weight"], m["a"], m["b"]))
    return out


def link(w, seed):
    """Every kind's scored pairs, strongest first. The same world and seed give the same list."""
    recs = records(w)
    out = []
    for kind in ("Person", "Taxpayer", "ForeignParty"):
        out += score(kind, recs[kind], seed)
    entries = [{"kind": kind, "label": "BankAccount" if r["source"] == "bank" else kind, "id": r["unique_id"],
                "written": r["written"]}
               for kind in ("Person", "Taxpayer", "ForeignParty") for r in recs[kind]]
    return {"settings": SETTINGS_VERSION, "cutoff": CUTOFF, "floor": FLOOR, "seed": seed,
            "records": {k: len(v) for k, v in recs.items()}, "pairs": out,
            "entities": entities(entries, out, CUTOFF)}


def entities(entries, pairs, cutoff):
    """The entity layer: one entity per group of entries joined by pairs at or above the cutoff (a chain counts:
    a~b and b~c make one entity), and one for every entry left alone, so every register entry has exactly one.
    Records are not merged: an entity only points at the entries it resolves. Its id is 'ENT-' plus the smallest
    entry id in it, so the same matches give the same ids; its name is that entry's name as written. For each entry, `weight` is its strongest match at or
    above the cutoff inside the entity (None for an entity of one)."""
    parent = {e["id"]: e["id"] for e in entries}

    def root(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    best = {}
    for m in pairs:
        if m["weight"] < cutoff or m["a"] not in parent or m["b"] not in parent:
            continue
        ra, rb = root(m["a"]), root(m["b"])
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)
        for x in (m["a"], m["b"]):
            best[x] = max(best.get(x, m["weight"]), m["weight"])
    groups = {}
    for e in entries:
        groups.setdefault(root(e["id"]), []).append(e)
    out = []
    for es in groups.values():
        es = sorted(es, key=lambda e: e["id"])
        out.append({"id": "ENT-" + es[0]["id"], "kind": es[0]["kind"], "size": len(es), "written": es[0].get("written"),
                    "records": [{"label": e["label"], "id": e["id"], "weight": best.get(e["id"]) if len(es) > 1 else None}
                                for e in es]})
    out.sort(key=lambda x: x["id"])
    return out


STORED = pathlib.Path(__file__).resolve().parents[1] / "data" / "linkage.json"


def link_or_stored(w, seed, firms):
    """link() when Splink is installed; otherwise the result the demo build stored (data/linkage.json) when it is
    for the same seed, size and settings, so the office loader rebuilds the demo without the build-only packages."""
    try:
        import splink  # noqa: F401
    except ImportError:
        if STORED.exists():
            m = json.loads(STORED.read_text())
            if (m.get("seed"), m.get("firms"), m.get("settings")) == (seed, firms, SETTINGS_VERSION):
                m.pop("firms")
                return m
        raise RuntimeError("record linkage needs Splink: pip install -r requirements-build.txt "
                           f"(the stored result {STORED.name} is for another seed or size)")
    return link(w, seed)


# ---------- self-test (our own plants; not evidence) ----------
def selftest(result, linkage):
    """Count, against our own planted labels, what the frozen cutoff suggests. Read after matching, never before."""
    above = {(m["a"], m["b"]) for m in result["pairs"] if m["weight"] >= result["cutoff"]}
    weight = {(m["a"], m["b"]): m["weight"] for m in result["pairs"]}
    want = {"same_person": [], "unkeyed_payee": [], "namesake": []}
    for l in linkage:
        if l["kind"] in want:
            want[l["kind"]].append(tuple(sorted(l["ids"])))
    planted = {p for v in want.values() for p in v}
    rep = {}
    for kind, pairs in want.items():
        rep[kind] = {"planted": len(pairs), "above_cutoff": sum(p in above for p in pairs),
                     "weights": [weight.get(p) for p in pairs]}
    rep["other_pairs_above_cutoff"] = sorted(f"{a}+{b}" for a, b in above - planted)
    return rep


def main(argv=None):
    import argparse
    from world import generate as G
    ap = argparse.ArgumentParser(description="Record linkage over a generated world (self-test, not evidence).")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--firms", type=int, default=G.BASE_FIRMS)
    ap.add_argument("--out", default=None, help="write the self-test report as JSON here")
    a = ap.parse_args(argv)
    w = G.build(a.seed, a.firms, registers=True)
    res = link(w, a.seed)
    rep = selftest(res, w.linkage)
    print(f"records {res['records']}; pairs kept {len(res['pairs'])}; above cutoff {res['cutoff']}: "
          f"{sum(m['weight'] >= res['cutoff'] for m in res['pairs'])}")
    print(json.dumps(rep, indent=1))
    if a.out:
        pathlib.Path(a.out).write_text(json.dumps({"seed": a.seed, "firms": a.firms, "note": "self-test, not evidence",
                                                   "settings": res["settings"], "cutoff": res["cutoff"],
                                                   "records": res["records"], "pairs_kept": len(res["pairs"]),
                                                   "pairs_above_cutoff": sum(m["weight"] >= res["cutoff"] for m in res["pairs"]),
                                                   "report": rep}, indent=1) + "\n")


if __name__ == "__main__":
    main()
