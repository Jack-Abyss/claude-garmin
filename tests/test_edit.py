"""In-place edit operations."""
import copy
import unittest

from garmin_workouts import build, check, edit, spec, tree
from tests.fixtures import CATALOG, swim_steps


class EditTests(unittest.TestCase):
    def setUp(self):
        self.w, _ = build.build_workout("Swim r15", "swim", swim_steps(), pool_unit="yd")
        self.w["workoutId"] = 99

    def test_rest_15_to_10_in_groups(self):
        log, _ = edit.apply_operations(self.w, [
            {"op": "update_step", "match": {"type": "rest", "value": 15}, "all": True, "set": {"rest": 10}},
            {"op": "update_step", "match": {"description_contains": "longer rest"}, "set": {"rest": 50}},
            {"op": "rename", "name": "Swim r10"},
        ])
        rests = [s["endConditionValue"] for p, s, _, _ in tree.iter_steps(tree.segment_steps(self.w))
                 if "." in p and s["stepType"]["stepTypeKey"] == "rest"]
        self.assertEqual(rests, [10.0, 10.0])
        self.assertEqual(tree.get_by_path(tree.segment_steps(self.w), "4")[0]["endConditionValue"], 50.0)
        self.assertEqual(self.w["workoutName"], "Swim r10")
        self.assertEqual(len(log), 4)

    def test_ambiguous_match_needs_all(self):
        with self.assertRaises(spec.SpecError):
            edit.apply_operations(self.w, [{"op": "update_step", "match": {"type": "rest", "value": 15},
                                          "set": {"rest": 10}}])

    def test_insert_remove_move_repeat(self):
        steps = tree.segment_steps(self.w)
        edit.apply_operations(self.w, [
            {"op": "insert_step", "after": "3", "step": {"rest": "lap", "description": "DRINK - press LAP"}},
            {"op": "set_repeat", "path": "3", "iterations": 5},
            {"op": "insert_step", "after": "3.1", "step": {"distance": 25, "description": "easy"}},
            {"op": "remove_step", "path": "2"},
        ])
        self.assertEqual(steps[1]["type"], "RepeatGroupDTO")
        self.assertEqual(steps[1]["numberOfIterations"], 5)
        self.assertEqual(len(steps[1]["workoutSteps"]), 3)
        self.assertEqual(steps[2]["endCondition"]["conditionTypeKey"], "lap.button")
        orders = [s["stepOrder"] for _, s, _, _ in tree.iter_steps(steps)]
        self.assertEqual(orders, list(range(1, len(orders) + 1)))
        # steps now: 1 wu, 2 repeat, 3 lap rest, 4 rest45, 5 repeat, 6 cd
        edit.apply_operations(self.w, [{"op": "move_step", "path": "3", "after": "5"}])
        self.assertEqual(steps[4]["endCondition"]["conditionTypeKey"], "lap.button")
        self.assertEqual(steps[5]["stepType"]["stepTypeKey"], "cooldown")

    def test_wrap_unwrap(self):
        edit.apply_operations(self.w, [{"op": "wrap_in_repeat", "paths": ["1", "2"], "iterations": 2}])
        steps = tree.segment_steps(self.w)
        self.assertEqual(steps[0]["type"], "RepeatGroupDTO")
        self.assertEqual(steps[1]["childStepId"], 2)
        edit.apply_operations(self.w, [{"op": "unwrap_repeat", "path": "1"}])
        self.assertEqual(steps[0]["stepType"]["stepTypeKey"], "warmup")

    def test_strength_edit_by_exercise(self):
        w, _ = build.build_workout("S", "strength", [
            {"repeat": 3, "steps": [{"exercise": "PULL_UP/BAND_ASSISTED_PULL_UP", "reps": 12, "weight_lb": -40},
                                    {"rest": 60}]}], catalog=CATALOG)
        edit.apply_operations(w, [
            {"op": "update_step", "match": {"exercise": "BAND_ASSISTED_PULL_UP"}, "set": {"reps": 15, "weight_lb": -30}},
            {"op": "insert_step", "before": {"match": {"exercise": "BAND_ASSISTED_PULL_UP"}},
             "step": {"exercise": "SQUAT/BODY_WEIGHT_WALL_SQUAT", "time": 45, "bodyweight": True}},
        ], CATALOG)
        kids = tree.segment_steps(w)[0]["workoutSteps"]
        self.assertEqual(kids[0]["exerciseName"], "BODY_WEIGHT_WALL_SQUAT")
        self.assertEqual(kids[1]["endConditionValue"], 15.0)
        self.assertEqual(kids[1]["weightValue"], -30.0)

    def test_stale_text_warning(self):
        w, _ = build.build_workout("S", "strength", [
            {"exercise": "PULL_UP/BAND_ASSISTED_PULL_UP", "reps": 18, "weight_lb": -40,
             "description": "assisted pull-up 40 lb support x18"}], catalog=CATALOG)
        _, warns = edit.apply_operations(w, [{"op": "update_step", "path": "1",
                                            "set": {"reps": 15, "weight_lb": -30}}], CATALOG)
        self.assertTrue(any("18 reps" in x and "40 lb" in x for x in warns))
        _, warns = edit.apply_operations(w, [{"op": "update_step", "path": "1",
                                            "set": {"reps": 12, "description": "x12"}}], CATALOG)
        self.assertFalse(any("still says" in x for x in warns))

    def test_paths_shift_and_errors(self):
        with self.assertRaises(spec.SpecError):
            edit.apply_operations(self.w, [{"op": "remove_step", "path": "42"}])
        with self.assertRaises(spec.SpecError):
            edit.apply_operations(self.w, [{"op": "explode"}])

    def test_inspect(self):
        rows = check.inspect_tree(self.w)
        self.assertEqual(rows[0]["end"], "300 yd")
        self.assertEqual(rows[2]["kind"], "repeat")
        self.assertEqual(rows[3]["path"], "3.1")
        self.assertEqual(rows[4]["end"], "0:15")
        summ = check.workout_summary(self.w)
        self.assertEqual(summ["total_distance"], "1300 yd")

    def test_clear_weight_and_kg_context(self):
        w, _ = build.build_workout("Gym", "strength", [
            {"exercise": "ROW/SEATED_CABLE_ROW", "reps": 12, "weight_kg": 40}, {"rest": 60}],
            catalog=CATALOG, weight_unit="kg")
        self.assertEqual(tree.segment_steps(w)[1]["weightUnit"]["unitKey"], "kilogram")
        self.assertEqual(spec.workout_weight_unit(w), "kilogram")
        edit.apply_operations(w, [{"op": "update_step", "path": "1", "set": {"weight_lb": None}}], CATALOG)
        self.assertIsNone(tree.segment_steps(w)[0]["weightValue"])

    def test_move_between_groups(self):
        w, _ = build.build_workout("Gym", "strength", [
            {"repeat": 3, "steps": [{"exercise": "PULL_UP/PULL_UP", "reps": 8, "bodyweight": True}, {"rest": 45}]},
            {"repeat": 3, "steps": [{"exercise": "SQUAT/AIR_SQUAT", "reps": 15, "bodyweight": True},
                                    {"exercise": "PLANK/PLANK", "time": 30, "bodyweight": True}, {"rest": 45}]},
        ], catalog=CATALOG)
        edit.apply_operations(w, [{"op": "move_step", "path": "2.2", "after": "1.1"}], CATALOG)
        rows = {r["path"]: r.get("exercise") for r in check.inspect_tree(w)}
        self.assertEqual(rows["1.2"], "PLANK/PLANK")
        self.assertEqual(rows["2.1"], "SQUAT/AIR_SQUAT")
        self.assertEqual(len(tree.segment_steps(w)[1]["workoutSteps"]), 2)

    def test_bare_distance_is_metres_and_keeps_display_unit(self):
        w, _ = build.build_workout("Run", "run", [{"distance": 5, "distance_unit": "km"}], catalog=CATALOG)
        edit.apply_operations(w, [{"op": "update_step", "path": "1", "set": {"distance": 3000}}], CATALOG)
        st = tree.segment_steps(w)[0]
        self.assertEqual(st["endConditionValue"], 3000.0)
        self.assertEqual(st["preferredEndConditionUnit"]["unitKey"], "kilometer")

    def test_rejects_broken_results(self):
        bad_ops = [
            [{"op": "set_repeat", "path": "3", "iterations": 0}],
            [{"op": "update_step", "path": "3", "set": {"repeat": "x"}}],
            [{"op": "replace_steps", "steps": []}],
            [{"op": "remove_step", "paths": ["3.1", "3.2"]}],
            [{"op": "move_step", "paths": ["1", "2"], "after": "4"}],
        ]
        for ops in bad_ops:
            w = copy.deepcopy(self.w)
            with self.assertRaises(spec.SpecError, msg=str(ops)):
                edit.apply_operations(w, ops)

    def test_duplicate_paths_remove_once(self):
        before = len(tree.segment_steps(self.w))
        edit.apply_operations(self.w, [{"op": "remove_step", "paths": ["2", "2"]}])
        self.assertEqual(len(tree.segment_steps(self.w)), before - 1)

    def test_set_pool_relabels_step_units(self):
        edit.apply_operations(self.w, [{"op": "set_pool", "length": 25, "unit": "m"}])
        units = {(s.get("preferredEndConditionUnit") or {}).get("unitKey")
                 for _, s, _, _ in tree.iter_steps(tree.segment_steps(self.w))}
        self.assertNotIn("yard", units)
        self.assertEqual(tree.segment_steps(self.w)[0]["endConditionValue"], 300.0)


if __name__ == "__main__":
    unittest.main()
