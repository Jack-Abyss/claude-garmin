"""Export to spec, field-by-field diff, readback."""
import copy
import unittest

from garmin_workouts import build, convert, edit, tree
from tests.fixtures import CATALOG, swim_steps


class ConvertTests(unittest.TestCase):
    def setUp(self):
        self.w, _ = build.build_workout("Swim", "swim", swim_steps(), pool_length=25, pool_unit="yd")
        self.w["workoutId"] = 99

    def test_export_round_trip(self):
        """workout_to_spec -> build_workout reproduces every field the diff compares."""
        swim, _ = build.build_workout("Swim", "swim", [
            {"type": "warmup", "distance": 300, "description": "easy"},
            {"rest": 20},
            {"repeat": 3, "skip_last_rest": True, "steps": [
                {"type": "main", "distance": 100, "swim_intensity": "moderate"}, {"rest": 15}]},
            {"rest": "lap", "description": "LAP"},
            {"type": "main", "lap_button": True, "stroke": "drill", "equipment": "kickboard"},
            {"type": "cooldown", "distance": 100, "stroke": "any",
             "secondary_target": {"swim_intensity": "easy"}},
        ], pool_length=25, pool_unit="yd")
        self.w["workoutId"] = 99
        bike, _ = build.build_workout("Bike", "bike", [
            {"type": "warmup", "time": "10:00", "target": {"hr": [110, 129]}},
            {"repeat": 2, "steps": [{"time": 240, "target": {"power_zone": 4}},
                                    {"type": "recovery", "time": 180, "target": {"cadence": [80, 90]}}]},
            {"lap_button": True},
        ])
        strength, _ = build.build_workout("Gym", "strength", [
            {"type": "warmup", "exercise": "WARM_UP", "reps": 10, "bodyweight": True},
            {"repeat": 4, "steps": [
                {"exercise": "PULL_UP/BAND_ASSISTED_PULL_UP", "reps": 12, "weight_lb": -40},
                {"exercise": "PLANK/SIDE_PLANK", "time": 30, "bodyweight": True},
                {"rest": 45}]},
            {"rest": "lap"},
            {"type": "cooldown", "exercise": "WARM_UP/STRETCH_QUAD", "time": 30, "weight_kg": 0},
        ], catalog=CATALOG)
        for w in (swim, bike, strength):
            spec = convert.workout_to_spec(w)
            rebuilt, _ = build.build_workout(spec["name"], spec["sport"], spec["steps"], spec["description"],
                                          spec.get("pool_length"), spec.get("pool_unit"), CATALOG)
            self.assertEqual(convert.diff_workouts(w, rebuilt, compare_names=True), [], spec["name"])
        # editor-matching defaults
        steps = tree.segment_steps(strength)
        self.assertEqual(steps[2]["endConditionCompare"], "")
        self.assertEqual(steps[2]["weightUnit"]["unitKey"], "pound")
        self.assertEqual(tree.segment_steps(swim)[4]["preferredEndConditionUnit"]["unitKey"], "yard")
        self.assertEqual(tree.segment_steps(swim)[5]["secondaryTargetValueTwo"], 0.0)

    def test_diff_reports_changes(self):
        a, _ = build.build_workout("A", "swim", [{"repeat": 4, "steps": [{"distance": 100}, {"rest": 15}]}],
                                pool_length=25, pool_unit="yd")
        self.w["workoutId"] = 99
        b = __import__("copy").deepcopy(a)
        edit.apply_operations(b, [{"op": "update_step", "path": "1.2", "set": {"rest": 10}}])
        self.assertEqual(convert.diff_workouts(a, b), ["step 1.2 value: 15.0 != 10.0"])

    def test_strip_for_create_and_readback(self):
        stored = copy.deepcopy(self.w)
        stored.update({"workoutId": 5, "estimateType": "TIME_ESTIMATED", "ownerId": 1})
        clean = edit.strip_for_create(stored)
        for f in ("workoutId", "estimateType", "ownerId"):
            self.assertNotIn(f, clean)
        self.assertEqual(convert.verify_readback(self.w, stored), [])
        tree.segment_steps(stored)[2]["workoutSteps"][0]["endConditionValue"] = 99.0
        self.assertTrue(convert.verify_readback(self.w, stored))


if __name__ == "__main__":
    unittest.main()
