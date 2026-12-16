"""Unit tests verifying SmartTurn invariants and core scenarios."""

import unittest
from smartturn_simple import JOBS, SCENARIOS, SHORTENABLE, Plane, make_planes, run


class TestSmartTurnSimple(unittest.TestCase):
    def test_critical_path_and_shortening_math(self):
        p = Plane("X", 0, 30)
        self.assertEqual(p.finish_estimate(0), 27)
        self.assertEqual(p.slack(0), 3)

        # Shortening clean (8->4) leaves unload+load=12 as critical (25 total);
        # shortening load (6->4) drops total to 23.
        p.jobs["clean"]["dur"] = 4
        self.assertEqual(p.finish_estimate(0), 25)
        p.jobs["load"]["dur"] = 4
        self.assertEqual(p.finish_estimate(0), 23)

    def test_late6_rescues_plane_c(self):
        late_news, trucks = SCENARIOS["late6"]
        planes = {p.name: p for p in run(make_planes(), late_news, trucks, verbose=False)}
        self.assertEqual(planes["C"].jobs["clear"]["end"], 31)
        self.assertLessEqual(planes["C"].jobs["clear"]["end"], planes["C"].deadline)
        self.assertEqual(planes["E"].jobs["clear"]["end"], 31)
        self.assertEqual(planes["F"].jobs["clear"]["end"], 40)

    def test_late15_reports_honest_delay(self):
        late_news, trucks = SCENARIOS["late15"]
        planes = {p.name: p for p in run(make_planes(), late_news, trucks, verbose=False)}
        self.assertEqual(planes["C"].jobs["clear"]["end"], 40)
        self.assertEqual(planes["C"].jobs["clear"]["end"] - planes["C"].deadline, 8)

    def test_precedence_and_fuel_truck_limits(self):
        for name, (late_news, trucks) in SCENARIOS.items():
            planes = run(make_planes(), late_news, trucks, verbose=False)
            for p in planes:
                self.assertIsNotNone(p.jobs["clear"]["end"], f"{name}: {p.name} unfinished")
                for k, j in p.jobs.items():
                    self.assertGreaterEqual(j["start"], p.arrives)
                    self.assertEqual(j["end"] - j["start"], j["dur"])
                    for dep in j["after"]:
                        self.assertGreaterEqual(j["start"], p.jobs[dep]["end"])
                    if k in JOBS and j["dur"] != JOBS[k][0]:
                        self.assertIn(k, SHORTENABLE)
            for minute in range(80):
                busy = sum(
                    1 for p in planes
                    if p.jobs["fuel"]["start"] <= minute < p.jobs["fuel"]["end"]
                )
                self.assertLessEqual(busy, trucks, f"{name} min {minute}: fuel busy {busy} > {trucks}")


if __name__ == "__main__":
    unittest.main()
