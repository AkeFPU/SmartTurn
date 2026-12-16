"""Compare SmartTurn against FCFS and EDF baselines + print a worst-first Supervisor Board."""

import sys
from smartturn_simple import FUEL_TRUCKS, SCENARIOS, SHORTENABLE, make_planes


def run_policy(planes, late_news, fuel_trucks, priority_fn, shorten=True, board_at=None):
    """Run the same turnaround loop with a chosen truck rule and optional shortening."""
    for now in range(80):
        for t, name, new_time in late_news:
            if t == now:
                p = next(p for p in planes if p.name == name)
                p.arrives = new_time
        if shorten:
            for p in planes:
                for k, short in SHORTENABLE.items():
                    if p.slack(now) < 0 and p.jobs[k]["start"] is None and p.jobs[k]["dur"] > short:
                        p.jobs[k]["dur"] = short
        trucks_busy = sum(1 for p in planes
                          if p.jobs["fuel"]["start"] is not None and not p.done("fuel", now))
        todo = [(p, k) for p in planes for k in p.ready(now)]
        todo.sort(key=lambda pk: priority_fn(pk[0], now))
        for p, k in todo:
            if k == "fuel":
                if trucks_busy >= fuel_trucks:
                    continue
                trucks_busy += 1
            p.jobs[k]["start"] = now
            p.jobs[k]["end"] = now + p.jobs[k]["dur"]
            if k == "reconcile" and p.name == "F":
                p.jobs["offload"] = {"dur": 8, "after": ["reconcile"], "start": None, "end": None}
                p.jobs["clear"]["after"].append("offload")
        if board_at == now:
            print_supervisor_board(planes, now, fuel_trucks)
    return planes


def print_supervisor_board(planes, now, fuel_trucks=FUEL_TRUCKS):
    """Show planes worst-first (RED / YELLOW / GREEN) so the supervisor spots trouble instantly."""
    busy = sum(1 for p in planes if p.jobs["fuel"]["start"] is not None and not p.done("fuel", now))
    print(f"\n=== SUPERVISOR BOARD @ 10:{now:02d} (min {now}) | Fuel trucks: {busy}/{fuel_trucks} ===")
    print(f"{'Plane':<6} {'Slack':>6} {'EstEnd':>7} {'Due':>5} {'Status':<8} {'Active / Reason'}")
    print("-" * 68)
    for p in sorted(planes, key=lambda x: (x.done("clear", now), x.slack(now), x.name)):
        s = p.slack(now)
        est = p.finish_estimate(now)
        active = [k for k, j in p.jobs.items() if j["start"] is not None and not p.done(k, now)]
        waiting_fuel = "fuel" in p.ready(now)
        if p.done("clear", now):
            tag = "RED" if p.jobs["clear"]["end"] > p.deadline else "GREEN"
            info = f"cleared at min {p.jobs['clear']['end']}"
        elif s < 0:
            tag = "RED"
            info = ", ".join(active) + (" [WAIT: fuel]" if waiting_fuel else " [behind deadline]")
        elif s <= 1 or waiting_fuel:
            tag = "YELLOW"
            info = ", ".join(active) + (" [WAIT: fuel]" if waiting_fuel else " [tight buffer]")
        else:
            tag = "GREEN"
            info = ", ".join(active) if active else f"arrives min {p.arrives}"
        print(f"{p.name:<6} {s:>+5}m {est:>7} {p.deadline:>5} {tag:<8} {info}")


def summarize(planes):
    on_time = sum(1 for p in planes if p.jobs["clear"]["end"] is not None and p.jobs["clear"]["end"] <= p.deadline)
    late_min = sum(max(0, p.jobs["clear"]["end"] - p.deadline) for p in planes if p.jobs["clear"]["end"] is not None)
    return on_time, len(planes), late_min


if __name__ == "__main__":
    policies = [
        ("FCFS (no shorten)",       lambda p, now: p.arrives,    False),
        ("EDF (no shorten)",        lambda p, now: p.deadline,   False),
        ("SmartTurn (least slack)", lambda p, now: p.slack(now), True),
    ]
    print(f"{'Scenario':<12} {'Policy':<24} {'OnTime':>8} {'TotalLate':>10}")
    print("-" * 58)
    for s_name, (late_news, trucks) in SCENARIOS.items():
        for p_name, key_fn, shorten in policies:
            res = run_policy(make_planes(), late_news, trucks, key_fn, shorten=shorten)
            ok, total, late = summarize(res)
            print(f"{s_name:<12} {p_name:<24} {ok:>2}/{total:<5} {late:>8} m")

    board_min = int(sys.argv[1]) if len(sys.argv) > 1 else 10
    late_news, trucks = SCENARIOS["late6"]
    run_policy(make_planes(), late_news, trucks, lambda p, now: p.slack(now), shorten=True, board_at=board_min)
