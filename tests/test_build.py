"""Building Garmin workout JSON from the step spec."""
import unittest

from garmin_workouts import build, spec, tree
from tests.fixtures import CATALOG, swim_steps


class BuildTests(unittest.TestCase):
    def test_swim_yards(self):
        w, warns = build.build_workout("Swim", "swim", swim_steps(), pool_length=25, pool_unit="yd")
        self.assertEqual(w["sportType"]["sportTypeKey"], "swimming")
        self.assertEqual(w["poolLengthUnit"]["unitKey"], "yard")
        steps = tree.segment_steps(w)
        self.assertEqual(steps[0]["endConditionValue"], 300.0)
        self.assertEqual(steps[0]["preferredEndConditionUnit"]["unitKey"], "yard")
        self.assertEqual(steps[1]["endCondition"]["conditionTypeKey"], "fixed.rest")
        self.assertEqual(steps[0]["strokeType"]["strokeTypeKey"], "free")
        self.assertEqual(steps[-1]["strokeType"]["strokeTypeKey"], "any_stroke")
        # repeat groups end in a rest with another step after -> warned
        self.assertTrue(any("last rest" in x for x in warns))

    def test_numbering_depth_first(self):
        w, _ = build.build_workout("Swim", "swim", swim_steps(), pool_unit="yd")
        orders = [s["stepOrder"] for _, s, _, _ in tree.iter_steps(tree.segment_steps(w))]
        self.assertEqual(orders, list(range(1, len(orders) + 1)))
        steps = tree.segment_steps(w)
        self.assertIsNone(steps[0]["childStepId"])
        self.assertEqual(steps[2]["childStepId"], 1)
        self.assertEqual({c["childStepId"] for c in steps[2]["workoutSteps"]}, {1})
        self.assertEqual(steps[4]["childStepId"], 2)
        self.assertEqual(steps[2]["numberOfIterations"], 4)
        self.assertEqual(steps[2]["endConditionValue"], 4.0)
        self.assertTrue(all(s["stepId"] is None for _, s, _, _ in tree.iter_steps(steps)))

    def test_swim_distance_unit_conversion(self):
        w, _ = build.build_workout("x", "swim", [{"distance": 100, "distance_unit": "m"}], pool_unit="yd")
        self.assertAlmostEqual(tree.segment_steps(w)[0]["endConditionValue"], 109.36, places=1)

    def test_bike_hr_and_lap(self):
        w, _ = build.build_workout("Bike", "bike", [
            {"type": "warmup", "time": "10:00"},
            {"time": "5:00", "target": {"hr": [145, 130]}},
            {"lap_button": True, "description": "follow the class"},
        ])
        s = tree.segment_steps(w)
        self.assertEqual(s[0]["endConditionValue"], 600)
        self.assertEqual(s[1]["targetType"]["workoutTargetTypeKey"], "heart.rate.zone")
        self.assertEqual((s[1]["targetValueOne"], s[1]["targetValueTwo"]), (130, 145))
        self.assertEqual(s[2]["endCondition"]["conditionTypeKey"], "lap.button")
        self.assertNotIn("poolLength", w)

    def test_run_distance_and_pace(self):
        w, _ = build.build_workout("Run", "run", [
            {"distance": 1, "distance_unit": "mi", "target": {"pace": ["9:00", "8:30"], "per": "mi"}}])
        s = tree.segment_steps(w)[0]
        self.assertAlmostEqual(s["endConditionValue"], 1609.344)
        self.assertLess(s["targetValueOne"], s["targetValueTwo"])

    def test_strength(self):
        w, warns = build.build_workout("S2", "strength", [
            {"repeat": 4, "steps": [
                {"exercise": "PULL_UP/BAND_ASSISTED_PULL_UP", "reps": 18, "weight_lb": -40},
                {"exercise": "SIDE_PLANK", "time": 30, "bodyweight": True},
                {"exercise": "ROW/SEATED_CABLE_ROW", "reps": 15},
                {"rest": 45},
            ]},
            {"rest": "lap", "description": "CHANGE STATION"},
        ], catalog=CATALOG)
        kids = tree.segment_steps(w)[0]["workoutSteps"]
        self.assertEqual(kids[0]["weightValue"], -40.0)
        self.assertEqual(kids[0]["weightUnit"]["unitKey"], "pound")
        self.assertEqual(kids[0]["endCondition"]["conditionTypeKey"], "reps")
        self.assertEqual(kids[1]["category"], "PLANK")
        self.assertEqual(kids[1]["weightValue"], 0.0)
        self.assertEqual(kids[3]["endCondition"]["conditionTypeKey"], "time")
        self.assertTrue(any("no weight set" in x for x in warns))

    def test_exercise_validation(self):
        with self.assertRaises(spec.SpecError):
            build.build_workout("x", "strength", [{"exercise": "PLANK/SEATED_CABLE_ROW", "reps": 5}], catalog=CATALOG)
        with self.assertRaises(spec.SpecError):  # ambiguous bare name
            build.build_workout("x", "strength", [{"exercise": "DUP_NAME", "reps": 5}], catalog=CATALOG)
        w, _ = build.build_workout("x", "strength", [{"exercise": "WARM_UP", "time": 30}], catalog=CATALOG)
        self.assertEqual(tree.segment_steps(w)[0]["category"], "WARM_UP")
        self.assertEqual(tree.segment_steps(w)[0]["exerciseName"], "")  # what Garmin's editor stores

    def test_bad_specs(self):
        for bad in ({"distance": 100, "time": 30}, {"foo": 1}, {"repeat": 2, "steps": []},
                    {"type": "sprint", "time": 30}, {"time": "abc"}):
            with self.assertRaises(spec.SpecError, msg=bad):
                build.build_workout("x", "run", [bad])
        with self.assertRaises(spec.SpecError):
            build.build_workout("x", "run", [{"distance": 100, "stroke": "free"}])
        with self.assertRaises(spec.SpecError):
            build.build_workout("x", "curling", [{"time": 30}])

    def test_parse_seconds(self):
        self.assertEqual(spec.parse_seconds("1:30"), 90)
        self.assertEqual(spec.parse_seconds("1:02:00"), 3720)
        self.assertEqual(spec.parse_seconds("2m"), 120)
        self.assertEqual(spec.parse_seconds(45), 45)

    def test_double_lap_rest_warning(self):
        _, warns = build.build_workout("Gym", "strength", [
            {"exercise": "PLANK/PLANK", "time": 30, "bodyweight": True},
            {"rest": "lap", "description": "CHANGE STATION"}, {"rest": "lap", "description": "CHANGE STATION"},
            {"exercise": "PLANK/SIDE_PLANK", "time": 30, "bodyweight": True}], catalog=CATALOG)
        self.assertTrue(any("two press-LAP rests" in w for w in warns))

    def test_zero_and_one_are_not_lap_or_missing(self):
        w, _ = build.build_workout("Run", "run", [{"rest": 1}, {"time": 60}], catalog=CATALOG)
        rest = tree.segment_steps(w)[0]
        self.assertEqual(rest["endCondition"]["conditionTypeKey"], "time")
        self.assertEqual(rest["endConditionValue"], 1.0)
        for bad in ({"reps": 0, "exercise": "PLANK/PLANK"}, {"time": 0}, {"distance": 0}):
            with self.assertRaises(spec.SpecError):
                build.build_workout("x", "strength" if "reps" in bad else "run", [bad], catalog=CATALOG)

    def test_target_without_type_is_a_spec_error(self):
        with self.assertRaises(spec.SpecError):
            build.build_workout("Run", "run", [{"time": 60, "target": {"per": "km"}}], catalog=CATALOG)

    def test_last_rest_warning_respects_explicit_false(self):
        group = {"repeat": 3, "steps": [{"distance": 100}, {"rest": 20}]}
        _, warns = build.build_workout("Swim", "swim", [group], pool_unit="yd", catalog=CATALOG)
        self.assertTrue(any("skip the last rest" in w for w in warns))
        _, warns = build.build_workout("Swim", "swim", [dict(group, skip_last_rest=False)],
                                       pool_unit="yd", catalog=CATALOG)
        self.assertFalse(any("skip the last rest" in w for w in warns))


if __name__ == "__main__":
    unittest.main()
