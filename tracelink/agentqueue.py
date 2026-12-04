"""One agent run at a time, in the order they were asked (step 4zm).

The case agent has one connection and one model key, so its runs take turns. Before 4zm a second request while one
ran was answered 429 and the page showed an error; now it waits its turn in a first-come line, and the page can ask
where it stands (`where(ticket)`: what the agent is doing now and how many runs are ahead) to say "Waiting for the
agent (1 ahead)". A run that waits longer than `wait_s` is turned away with `Busy`, which the page shows with a Retry.
"""

import contextlib
import itertools
import threading
import time


class Busy(Exception):
    """Waited `wait_s` and the agent was still working on other runs."""


KINDS = {"brief": "Brief me", "ask": "a question", "guesses": "suggestions", "explanations": "the explanations"}


class AgentQueue:
    def __init__(self, wait_s=240):
        self.wait_s = wait_s
        self.cv = threading.Condition()
        self.line = []          # runs waiting, first come first
        self.running = None     # the run the agent is on now
        self.seq = itertools.count(1)

    @contextlib.contextmanager
    def turn(self, kind, ref, ticket=None):
        me = {"n": next(self.seq), "kind": kind, "ref": ref, "ticket": ticket or None, "since": time.monotonic()}
        with self.cv:
            self.line.append(me)
            ok = self.cv.wait_for(lambda: self.running is None and self.line[0] is me, timeout=self.wait_s)
            if not ok:
                self.line.remove(me)
                self.cv.notify_all()
                took = f"{self.wait_s // 60:g} minutes" if self.wait_s >= 120 else f"{self.wait_s:g} s"
                raise Busy(f"The agent was still busy with other cases after {took}.")
            self.line.pop(0)
            me["started"] = time.monotonic()
            self.running = me
        try:
            yield round(me["started"] - me["since"], 1)     # seconds this run waited
        finally:
            with self.cv:
                self.running = None
                self.cv.notify_all()

    def where(self, ticket=None):
        """What the agent is doing now, and where `ticket` stands: ahead = runs before it (0 = it is running)."""
        with self.cv:
            now = time.monotonic()
            run = self.running
            out = {"running": None if run is None else
                   {"kind": run["kind"], "what": KINDS.get(run["kind"], run["kind"]), "ref": run["ref"],
                    "seconds": round(now - run["started"], 1), "mine": bool(ticket) and run["ticket"] == ticket},
                   "waiting": len(self.line)}
            if ticket:
                if run is not None and run["ticket"] == ticket:
                    out["ahead"] = 0
                else:
                    pos = next((i for i, x in enumerate(self.line) if x["ticket"] == ticket), None)
                    out["ahead"] = None if pos is None else pos + (run is not None)
            return out
