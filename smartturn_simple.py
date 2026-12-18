"""SmartTurn (simple version). Minute 0 = 10:00. Standard library only."""

import sys

FUEL_TRUCKS = 3

# 1. Each job: (duration, jobs it must wait for)   <- this is the DAG
JOBS = {
    "deplane":   (6,  []),
    "unload":    (6,  []),
    "clean":     (8,  ["deplane"]),
    "fuel":      (10, []),
    "catering":  (6,  []),
    "load":      (6,  ["unload"]),
    "board":     (10, ["clean", "catering", "load"]),
    "reconcile": (2,  ["board"]),
    "clear":     (1,  ["reconcile", "fuel"]),
}
SHORTENABLE = {"clean": 4, "load": 4, "unload": 4}   # may shorten when late (quick tidy / extra loaders). Others: never.


class Plane:
    """One aircraft turnaround with its own job DAG state."""

    def __init__(self, name, arrives, deadline):
        self.name, self.arrives, self.deadline = name, arrives, deadline
        self.jobs = {k: {"dur": d, "after": list(a), "start": None, "end": None}
                     for k, (d, a) in JOBS.items()}

    def done(self, job, now):                    # has this job finished?
        e = self.jobs[job]["end"]
        return e is not None and e <= now

    def ready(self, now):                        # jobs whose waits are over
        return [k for k, j in self.jobs.items()
                if j["start"] is None and now >= self.arrives
                and all(self.done(a, now) for a in j["after"])]

    def finish_estimate(self, now):              # critical path of what is left
        memo = {}
        def end(k):
            if k not in memo:
                j = self.jobs[k]
                if j["end"] is not None:
                    memo[k] = j["end"]
                else:
                    s = j["start"] if j["start"] is not None else max(
                        [now, self.arrives] + [end(a) for a in j["after"]])
                    memo[k] = s + j["dur"]
            return memo[k]
        return max(end(k) for k in self.jobs)

    def slack(self, now):                        # spare minutes (negative = late)
        return self.deadline - self.finish_estimate(now)


def run(planes, late_news, fuel_trucks=FUEL_TRUCKS, verbose=True):
    """Run minute-by-minute replanning over an 80-minute window."""
    for now in range(80):
        for t, name, new_time in late_news:      # radio: "plane X will be late"
            if t == now:
                p = next(p for p in planes if p.name == name)
                p.arrives = new_time
                if verbose:
                    print(f"{now}: {name} now arrives at minute {new_time}")
        for p in planes:                         # behind? shorten allowed jobs
            for k, short in SHORTENABLE.items():
                if p.slack(now) < 0 and p.jobs[k]["start"] is None and p.jobs[k]["dur"] > short:
                    p.jobs[k]["dur"] = short
                    if verbose:
                        print(f"{now}: {p.name} behind -> shortening {k}")
        trucks_busy = sum(1 for p in planes     #counts how many planes currently have "fuel" running
                          if p.jobs["fuel"]["start"] is not None
                          and not p.done("fuel", now))
        todo = [(p, k) for p in planes for k in p.ready(now)]
        todo.sort(key=lambda pk: pk[0].slack(now))      # least slack first
        for p, k in todo:
            if k == "fuel":
                if trucks_busy >= fuel_trucks:
                    continue                            # no truck: wait
                trucks_busy += 1
                if verbose:
                    print(f"{now}: {p.name} gets a fuel truck (slack {p.slack(now)})")
            p.jobs[k]["start"] = now
            p.jobs[k]["end"] = now + p.jobs[k]["dur"]
            if k == "reconcile" and p.name == "F":      # no-show bag found!
                p.jobs["offload"] = {"dur": 8, "after": ["reconcile"],
                                     "start": None, "end": None}
                p.jobs["clear"]["after"].append("offload")
                if verbose:
                    print(f"{now}: F bag without passenger -> offload added")
    if verbose:
        for p in planes:
            t = p.jobs["clear"]["end"]
            if t is None:
                print(f"{p.name}: UNFINISHED (did not clear in 80 min), deadline {p.deadline}")
            else:
                print(f"{p.name}: cleared at minute {t}, deadline {p.deadline} ->",
                      "ON TIME" if t <= p.deadline else f"LATE by {t - p.deadline}")
    return planes


def make_planes():
    """Default 6-plane bank (A-F) with ~30 min gate turnaround deadlines."""
    return [Plane("A", 0, 30), Plane("B", 1, 31), Plane("C", 2, 32),
            Plane("D", 3, 33), Plane("E", 4, 31), Plane("F", 5, 35)]


SCENARIOS = {
    "baseline":   ([], 3),               # no late arrivals; F still has no-show bag
    "late6":      ([(1, "C", 8)], 3),    # C lands 6 min late -> rescued by shortening
    "late15":     ([(1, "C", 17)], 3),   # C lands 15 min late -> cannot be rescued (LATE by 8)
    "two_trucks": ([(1, "C", 8)], 2),    # C lands 6 min late with only 2 fuel trucks
}

if __name__ == "__main__":
    name = sys.argv[1] if len(sys.argv) > 1 else "late6"
    if name not in SCENARIOS:
        print(f"Unknown scenario '{name}'. Choose from: {', '.join(SCENARIOS)}")
        raise SystemExit(1)
    late_news, trucks = SCENARIOS[name]
    print(f"=== Scenario: {name} (fuel trucks: {trucks}) ===")
    run(make_planes(), late_news, fuel_trucks=trucks)
