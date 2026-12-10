"""Interval analysis of recorded laps."""
import unittest

from garmin_workouts import intervals


class IntervalTests(unittest.TestCase):
    def test_medians_sets_fade(self):
        times = [40.0, 40.2, 39.0, 40.4, 39.6, 41.0, 39.4, 40.0, 42.2, 43.6, 39.0, 40.8]
        laps = [{"distance": 200, "duration_s": 200, "rest_after_s": 30}]
        for t in times:
            laps.append({"distance": 50, "duration_s": t, "strokes": 20, "rest_after_s": 60})
            laps.append({"distance": 0, "duration_s": 60})
        laps.append({"distance": 200, "duration_s": 282})
        st = intervals.interval_stats(laps, "yd")
        self.assertEqual(st["reps"], 12)
        self.assertEqual(st["median_s"], 40.1)
        self.assertAlmostEqual(st["fade_s"], 1.5, places=2)
        self.assertEqual(len(st["sets"]), 1)

    def test_sets_split_on_long_rest(self):
        laps = []
        for s in range(3):
            for r in range(4):
                laps.append({"distance": 100, "duration_s": 93 + s, "rest_after_s": 15 if r < 3 else 45})
        st = intervals.interval_stats(laps, "yd")
        self.assertEqual([x["reps"] for x in st["sets"]], [4, 4, 4])
        self.assertEqual(st["sets"][2]["median"], "1:35")

    def test_garmin_phase_labels_exclude_warmup_and_cooldown(self):
        laps = [{"distance": 100, "duration_s": 120, "rest_after_s": 20, "phase": "warmup"}]
        laps += [{"distance": 100, "duration_s": 95 + i, "rest_after_s": 15, "phase": "active"} for i in range(6)]
        laps += [{"distance": 100, "duration_s": 130, "rest_after_s": 0, "phase": "cooldown"}]
        out = intervals.interval_stats(laps, "yd")
        self.assertEqual(out["reps"], 6)
        self.assertEqual(out["median_s"], 97.5)
        self.assertEqual([x["why"].split()[0] for x in out["excluded_reps"]], ["warmup", "cooldown"])


if __name__ == "__main__":
    unittest.main()
