"""Home addresses on the company register: every person gets one (LIVES_AT), so two entries for one person can be
compared on more than the name. Used by world/registers.py (the demo's register stage) and by the blind linkage
run (world/blind/linkage_grade.py), which adds homes and nothing else before the blind planter's script runs."""

import random

from world import generate as G

HOME_STREETS = ["Acacia Avenue", "Baobab Close", "Cedar Street", "Daisy Lane", "Elm Road", "Fig Tree Drive",
                "Gum Street", "Hibiscus Way", "Ironwood Crescent", "Jacaranda Road", "Kiaat Lane", "Lemon Grove"]


def lives(w, pid, text):
    """Person `pid` lives at `text` (an address node is made or reused)."""
    w.link("LIVES_AT", "Person", pid, "Address", w.address(text), sourcePk=f"company-register:home:{pid}")


def homes(w, r):
    """A home address for every person already on the register, drawn from `r`. Returns {person id: address}."""
    used = set(w.addresses.values())
    home = {}
    for p in list(w.nodes["Person"]):
        while True:
            a = f"{r.randint(1, 180)} {r.choice(HOME_STREETS)}, {r.choice(G.TOWNS)}"
            if a not in used:
                used.add(a)
                break
        home[p["id"]] = a
        lives(w, p["id"], a)
    return home


def add_homes(w, seed):
    """Homes only, on their own stream: the blind linkage worlds' register stage."""
    return homes(w, random.Random(f"homes:{seed}"))
