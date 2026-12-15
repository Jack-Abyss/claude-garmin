"""Regression tests for the adversarial review: bad input fails cleanly, edits are
all-or-nothing, and export -> rebuild keeps what Garmin stored."""
import copy
import json
import unittest

from garmin_workouts import build, check, convert, edit, spec, tools_workouts, tree
from tests.fixtures import CATALOG, swim_steps


def swim():
    w, _ = build.build_workout("Swim", "swim", swim_steps(), pool_unit="yd")
    return w


def strength(steps, weight_unit="pound"):
    w, warns = build.build_workout("S", "strength", steps, catalog=CATALOG, weight_unit=weight_unit)
    return w, warns


class AtomicEdits(unittest.TestCase):
    def test_failed_operation_leaves_workout_untouched(self):
        w = swim()
        before = copy.deepcopy(w)
        with self.assertRaises(spec.SpecError):
            edit.apply_operations(w, [{"op": "rename", "name": "changed"},
                                      {"op": "update_step", "path": "99", "set": {"time": 10}}])
        self.assertEqual(w, before)


class BadInput(unittest.TestCase):
    def bad(self, ops, w=None):
        w = w or swim()
        before = copy.deepcopy(w)
        with self.assertRaises(spec.SpecError):
            edit.apply_operations(w, ops)
        self.assertEqual(w, before)

    def test_string_paths_is_one_path(self):
        w = swim()
        edit.apply_operations(w, [{"op": "update_step", "paths": "1", "set": {"description": "x"}}])
        self.assertEqual(tree.segment_steps(w)[0]["description"], "x")

    def test_numeric_path_with_fraction_rejected(self):
        self.bad([{"op": "update_step", "path": 3.10, "set": {"description": "x"}}])

    def test_repeat_counts(self):
        for n in (2.5, True, float("inf"), 10**30, 0):
            self.bad([{"op": "set_repeat", "path": "3", "iterations": n}])
            with self.assertRaises(spec.SpecError):
                build.build_workout("x", "run", [{"repeat": n, "steps": [{"time": 60}]}])

    def test_rest_zero_and_null_end(self):
        self.bad([{"op": "update_step", "path": "2", "set": {"rest": 0}}])
        self.bad([{"op": "update_step", "path": "1", "set": {"distance": None}}])
        with self.assertRaises(spec.SpecError):
            build.build_workout("x", "run", [{"rest": 0}])

    def test_set_pool(self):
        self.bad([{"op": "set_pool", "unit": "km"}])
        self.bad([{"op": "set_pool", "length": -25}])

    def test_stroke_outside_swim(self):
        w, _ = build.build_workout("r", "run", [{"time": 60}])
        self.bad([{"op": "update_step", "path": "1", "set": {"stroke": "free"}}], w)

    def test_zones_and_ranges(self):
        for target in ({"hr_zone": 0}, {"hr_zone": 6}, {"power_zone": 8}, {"hr": [-5, 400]},
                       {"power": [0, 0]}, {"hr": [float("nan"), 150]}):
            with self.assertRaises(spec.SpecError, msg=target):
                build.build_workout("x", "bike", [{"time": 60, "target": target}])

    def test_text_fields(self):
        with self.assertRaises(spec.SpecError):
            build.build_workout("x", "run", [{"time": 60, "description": 5}])
        with self.assertRaises(spec.SpecError):
            build.build_workout("x", "strength", [{"exercise": 5, "reps": 5}], catalog=CATALOG)

    def test_rest_shorthand_rejects_other_end_keys(self):
        with self.assertRaises(spec.SpecError):
            build.build_workout("x", "run", [{"rest": 30, "target": {"hr_zone": 1}}])

    def test_parse_seconds(self):
        for v in (True, float("nan"), "6:63", float("inf")):
            with self.assertRaises(spec.SpecError, msg=v):
                spec.parse_seconds(v)
        self.assertEqual(spec.fmt_seconds(299.96), "5:00")


class TypeAndEndCondition(unittest.TestCase):
    def test_rest_key_makes_a_rest_step(self):
        w = swim()
        edit.apply_operations(w, [{"op": "update_step", "path": "1", "set": {"rest": 20}}])
        s = tree.segment_steps(w)[0]
        self.assertEqual((s["stepType"]["stepTypeKey"], s["endCondition"]["conditionTypeKey"]),
                         ("rest", "fixed.rest"))
        self.assertIsNone(s["strokeType"]["strokeTypeKey"])

    def test_swim_rest_to_interval_uses_time(self):
        w = swim()
        edit.apply_operations(w, [{"op": "update_step", "path": "2", "set": {"type": "interval"}}])
        self.assertEqual(tree.segment_steps(w)[1]["endCondition"]["conditionTypeKey"], "time")


class GenericExerciseNames(unittest.TestCase):
    def test_web_only_generic_name_becomes_bare_category(self):
        cat = {"CORE": {"CORE", "BIRD_DOG"}, "PLANK": {"PLANK"}}
        self.assertEqual(build.resolve_exercise("CORE/CORE", cat), ("CORE", None))
        self.assertEqual(build.resolve_exercise("PLANK/PLANK", cat), ("PLANK", "PLANK"))
        w, warns = build.build_workout("x", "strength", [{"exercise": "CORE/CORE", "time": 30,
                                                          "bodyweight": True}], catalog=cat)
        s = tree.segment_steps(w)[0]
        self.assertEqual((s["category"], s["exerciseName"]), ("CORE", ""))
        self.assertTrue(any("bare category" in x for x in warns))

    def test_generic_match_finds_blank_stored_name(self):
        cat = {"CORE": {"CORE", "BIRD_DOG"}}
        w, _ = build.build_workout("x", "strength", [{"exercise": "CORE", "reps": 5, "bodyweight": True}],
                                   catalog=cat)
        log, _ = edit.apply_operations(w, [{"op": "update_step", "match": {"exercise": "CORE/CORE"},
                                            "set": {"reps": 6}}], cat)
        self.assertEqual(tree.segment_steps(w)[0]["endConditionValue"], 6.0)


class Warnings(unittest.TestCase):
    def test_stale_weight_in_other_unit(self):
        w, _ = strength([{"exercise": "SQUAT/AIR_SQUAT", "reps": 10, "weight_lb": 8.8,
                          "description": "4 kg DB"}])
        _, warns = edit.apply_operations(w, [{"op": "update_step", "path": "1", "set": {"weight_kg": 6}}],
                                         CATALOG)
        self.assertTrue(any("4 kg" in x for x in warns), warns)

    def test_stale_repeat_count_in_sibling_text(self):
        w = swim()
        tree.segment_steps(w)[1]["description"] = "NEXT: 4 x 100"
        _, warns = edit.apply_operations(w, [{"op": "set_repeat", "path": "3", "iterations": 5}])
        self.assertTrue(any("4 x" in x for x in warns), warns)

    def test_timed_bodyweight_step_without_weight(self):
        _, warns = strength([{"exercise": "SQUAT/BODY_WEIGHT_WALL_SQUAT", "time": 45}])
        self.assertTrue(any("prefill" in x for x in warns))

    def test_unmeasurable_targets(self):
        _, warns = strength([{"exercise": "SQUAT/AIR_SQUAT", "reps": 10, "bodyweight": True,
                              "target": {"cadence": [80, 90]}}])
        self.assertTrue(any("cannot measure" in x for x in warns))
        w, warns = build.build_workout("s", "swim", [{"distance": 100, "target": {"power": [100, 200]}}],
                                       pool_unit="m")
        self.assertTrue(any("cannot measure" in x for x in warns))

    def test_kickboard_warned_once(self):
        _, warns = build.build_workout("s", "swim", [{"distance": 100, "equipment": "kickboard"}],
                                       pool_unit="m")
        self.assertEqual(sum("kickboard" in x for x in warns), 1)

    def test_bodyweight_sentinel(self):
        w, _ = strength([{"exercise": "SQUAT/AIR_SQUAT", "reps": 10, "weight_lb": 1}])
        tree.segment_steps(w)[0]["weightValue"] = -0.9987
        self.assertTrue(any("bodyweight marker" in x for x in check.validate_workout(w, CATALOG)))
        self.assertTrue(convert.workout_to_spec(w)["steps"][0].get("bodyweight"))


class ReplaceText(unittest.TestCase):
    def test_replace_and_missing(self):
        w = swim()
        log, _ = edit.apply_operations(w, [{"op": "replace_text", "old": "on 2:00", "new": "on 1:55"}])
        self.assertEqual(len(log), 2)
        texts = [s.get("description") for _, s, _, _ in tree.iter_steps(tree.segment_steps(w))]
        self.assertNotIn("on 2:00", texts)
        with self.assertRaises(spec.SpecError):
            edit.apply_operations(w, [{"op": "replace_text", "old": "nowhere", "new": "x"}])

    def test_within_and_workout_description(self):
        w = swim()
        w["description"] = "main set on 2:00"
        log, _ = edit.apply_operations(w, [{"op": "replace_text", "old": "on 2:00", "new": "on 1:50",
                                            "within": "3", "include_workout": True}])
        self.assertEqual(len(log), 2)
        self.assertEqual(w["description"], "main set on 1:50")
        self.assertEqual(tree.get_by_path(tree.segment_steps(w), "5.1")[0]["description"], "on 2:00")


class ExportRoundTrip(unittest.TestCase):
    def rebuild(self, w):
        sp = convert.workout_to_spec(w)
        again, _ = build.build_workout(sp["name"], sp["sport"], sp["steps"], sp["description"] or None,
                                       sp.get("pool_length"), sp.get("pool_unit"), CATALOG,
                                       sp.get("weight_unit") or "lb")
        return sp, again

    def test_kg_workout_and_rest_extras(self):
        w, _ = strength([{"exercise": "SQUAT/AIR_SQUAT", "reps": 10, "weight_kg": 20},
                         {"type": "rest", "time": 60, "weight_kg": 2.5}], weight_unit="kg")
        sp, again = self.rebuild(w)
        self.assertEqual(sp["weight_unit"], "kg")
        self.assertEqual(convert.diff_workouts(w, again), [])

    def test_swim_pace_per_100yd(self):
        w, _ = build.build_workout("s", "swim", [{"distance": 100, "target": {"pace": ["1:40", "1:30"],
                                                                                "per": "100yd"}}],
                                   pool_unit="yd")
        sp, again = self.rebuild(w)
        self.assertEqual(sp["steps"][0]["target"]["per"], "100yd")
        self.assertEqual(convert.diff_workouts(w, again), [])
        self.assertIn("/100yd", check.inspect_tree(w)[0]["target"])


class WriteToolResults(unittest.TestCase):
    def test_readback_problems_are_not_ok(self):
        out = tools_workouts.checked({"ok": True, "workout_id": 1}, ["step 2 missing"])
        self.assertFalse(out["ok"])
        self.assertEqual(out["error"], tools_workouts.READBACK_ERROR)
        self.assertTrue(out["written"])
        json.dumps(out)

    def test_repush_note_without_queue_access(self):
        self.assertIn("send_workout_to_device", tools_workouts.repush_note(object(), 1))


if __name__ == "__main__":
    unittest.main()
