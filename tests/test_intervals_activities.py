"""Interval analysis edge cases and the activity / calendar tools, with fake clients."""
import copy
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

import garmin_mcp
from garmin_workouts import intervals, remote, tools_activities, tools_calendar

YD = 0.9144


def collect(module, client):
    tools = {}

    def tool(read, destructive=False, idempotent=None):
        def deco(fn):
            tools[fn.__name__] = fn
            return fn
        return deco
    module.register(tool, lambda: client)
    return tools


def rep_laps(spec):
    """spec: (distance, duration, step, phase) tuples -> interval_stats laps with lap-sum rests."""
    laps = [{"lap": i + 1, "distance": d, "duration_s": t, "step": s, "phase": p}
            for i, (d, t, s, p) in enumerate(spec)]
    for i, lap in enumerate(laps):
        rest, j = 0.0, i + 1
        while j < len(laps) and intervals.is_rest_lap(laps[j]):
            rest += laps[j]["duration_s"]
            j += 1
        lap["rest_after_s"] = rest
    return laps


class IntervalEdgeCases(unittest.TestCase):
    def test_buoy_reps_on_shorter_rest_are_a_separate_block(self):
        spec = [(50, 48.0, 2, None), (0, 20, 3, None), (50, 45.0, 2, None), (0, 30, 4, None)]
        for t in (40.0, 40.2, 39.0, 40.4, 39.6, 41.0, 39.4, 40.0, 42.2, 43.6, 39.0, 40.8):
            spec += [(50, t, 8, None), (0, 60, 9, None)]
        out = intervals.interval_stats(rep_laps(spec), "yd")
        self.assertEqual(out["reps"], 12)
        self.assertEqual(out["median_s"], 40.1)
        self.assertEqual([b["reps"] for b in out["other_blocks"]], [2])

    def test_rounds_with_their_own_step_index_stay_one_set(self):
        spec = []
        for r, step in enumerate((6, 10, 14)):
            for k in range(4):
                spec += [(100, 93 + r, step, None), (0, 15 if k < 3 else 45, step + 1, None)]
        out = intervals.interval_stats(rep_laps(spec), "yd")
        self.assertEqual((out["reps"], [s["reps"] for s in out["sets"]]), (12, [4, 4, 4]))

    def test_one_odd_length_is_suspect_not_a_block_split(self):
        spec = []
        for i in range(12):
            spec += [(75 if i == 5 else 50, 38 + i % 3, None, None), (0, 60, None, None)]
        out = intervals.interval_stats(rep_laps(spec), "yd")
        self.assertEqual(out["reps"], 11)
        self.assertEqual(len(out["suspect_laps"]), 1)
        self.assertEqual(len(out["sets"]), 1)

    def test_run_recoveries_with_distance_are_not_reps(self):
        spec = []
        for i in range(6):
            spec += [(400, 90 + i, None, "active"), (200, 75, None, "recovery")]
        out = intervals.interval_stats(rep_laps(spec), "m")
        self.assertEqual(out["reps"], 6)
        self.assertEqual(out["other_blocks"], [])
        spec = [(400, 90 + i, None, None) if k == 0 else (200, 70, None, None) for i in range(6) for k in (0, 1)]
        out = intervals.interval_stats(rep_laps(spec), "m")
        self.assertEqual((out["reps"], out["recovery_laps"]), (6, 5))

    def test_missed_rep_and_untimed_work_are_reported(self):
        spec = [(50, 44.0, 2, None), (0, 20, 3, None), (50, 46.0, 4, None), (0, 20, 5, None),
                (50, 41.9, 2, None), (0, 20, 3, None), (0, 47.8, 4, None), (0, 20, 5, None),
                (50, 43.7, 2, None), (0, 20, 3, None), (50, 50.3, 4, None), (0, 20, 5, None)]
        out = intervals.interval_stats(rep_laps(spec), "yd")
        self.assertIn("missed rep", out["suspect_laps"][0]["why"])
        self.assertEqual(set(out["by_step"]), {"2", "4"})
        spec = [(50, 40, 2, "active"), (0, 20, 3, "rest"), (0, 73, 5, "active"), (0, 20, 6, "rest"),
                (50, 41, 2, "active"), (0, 20, 3, "rest"), (50, 42, 2, "active")]
        out = intervals.interval_stats(rep_laps(spec), "yd")
        self.assertEqual(len(out["untimed_work"]), 1)
        self.assertEqual(out["reps"], 3)

    def test_short_sets_and_missing_times(self):
        out = intervals.interval_stats(rep_laps([(100, 90, None, None), (0, 15, None, None),
                                                 (100, 95, None, None)]), "m")
        self.assertIsNone(out["fade_s"])
        five = intervals.interval_stats(rep_laps([(100, t, None, None) for t in (90, 91, 92, 93, 99)]), "m")
        self.assertEqual(five["fade_s"], round((93 + 99) / 2 - (90 + 91) / 2, 2))
        laps = rep_laps([(100, 90, None, None), (100, 91, None, None)])
        laps.append({"distance": 100, "duration_s": None})
        out = intervals.interval_stats(laps, "m")
        self.assertEqual((out["reps"], len(out["suspect_laps"])), (2, 1))


    def test_unstructured_swim_does_not_merge_sets_across_a_200(self):
        spec = []
        for _ in range(8):
            spec += [(50, 45, None, None), (0, 20, None, None)]
        spec += [(200, 200, None, None), (0, 30, None, None)]
        for _ in range(12):
            spec += [(50, 40, None, None), (0, 20, None, None)]
        out = intervals.interval_stats(rep_laps(spec), "yd")
        self.assertEqual((out["reps"], [b["reps"] for b in out["other_blocks"]], out["suspect_laps"]), (12, [8], []))

    def test_rest_laps_sharing_the_work_step_are_not_missed_reps(self):
        spec = []
        for _ in range(10):
            spec += [(100, 90, 2, None), (0, 20, 2, None)]
        out = intervals.interval_stats(rep_laps(spec), "yd")
        self.assertEqual((out["reps"], out["rest_median_s"], out["suspect_laps"]), (10, 20.0, []))

class FakeActivityClient:
    def __init__(self, rows, summary=None, phases=None):
        t0 = datetime(2026, 11, 2, 18, 0, 0, tzinfo=timezone.utc)
        self.laps, self.typed = [], []
        for start_offset, dist, dur, step, phase in rows:
            ts = (t0 + timedelta(seconds=start_offset)).strftime("%Y-%m-%dT%H:%M:%S.0")
            self.laps.append({"startTimeGMT": ts, "distance": dist * YD, "duration": dur, "wktStepIndex": step})
            if phase:
                self.typed.append({"startTimeGMT": ts, "type": f"INTERVAL_{phase}", "elapsedDuration": dur})
        self.summary = {"poolLength": 25.0, "unitOfPoolLength": {"unitKey": "yard"}, **(summary or {})}

    def get_activity(self, aid):
        return {"activityName": "swim", "summaryDTO": self.summary}

    def get_activity_typed_splits(self, aid):
        return {"splits": self.typed}

    def get_activity_splits(self, aid):
        return {"lapDTOs": copy.deepcopy(self.laps)}


class IntervalTool(unittest.TestCase):
    def test_wall_clock_rest_kicks_rpe_and_feel(self):
        rows, t = [], 0.0

        def add(dist, dur, step, phase, pause=0.0):
            nonlocal t
            rows.append((t, dist, dur, step, phase))
            t += dur + pause
        for k in range(4):
            add(50, 42, 2, "ACTIVE")
            add(0, 20, 3, "REST", pause=12 if k == 1 else 0)     # watch paused after this rest
        add(0, 30, 4, "REST")
        for _ in range(3):
            add(0, 73, 5, "ACTIVE")                              # lap-button kick: no distance
            add(0, 20, 6, "REST")
        for _ in range(4):
            add(50, 40, 8, "ACTIVE")
            add(0, 20, 9, "REST")
        client = FakeActivityClient(rows, {"directWorkoutRpe": 40, "directWorkoutFeel": 75})
        out = collect(tools_activities, client)["get_interval_stats"](1, include_laps=True)
        reps = [lap for lap in out["laps"] if lap["distance"] == 50]
        self.assertEqual(reps[1]["rest_after_s"], 32.0)   # 20 s rest lap + 12 s paused
        self.assertEqual(reps[1]["rest_laps_s"], 20.0)
        self.assertEqual(reps[3]["rest_after_s"], 50.0)   # stops at the first kick lap
        self.assertEqual((out["rpe"], out["feel"]), (4.0, "strong"))


class FakeSetsClient:
    def __init__(self, ignore_writes=False):
        act = {"setType": "ACTIVE", "exercises": [{"category": "PULL_UP", "name": "BAND_ASSISTED_PULL_UP"}],
               "repetitionCount": 11, "weight": 0.0, "duration": 60.0}
        self.sets = [{"setType": "ACTIVE", "exercises": [{"category": "INDOOR_BIKE", "name": None}],
                      "repetitionCount": None, "weight": None, "duration": 660.0},
                     {"setType": "REST", "exercises": [], "duration": 420.0},
                     act, {"setType": "REST", "exercises": [], "duration": 45.0},
                     dict(act, repetitionCount=18, weight=22679.6)]
        self.ignore_writes, self.put = ignore_writes, None

    def get_activity_exercise_sets(self, aid):
        return {"exerciseSets": copy.deepcopy(self.put if self.put else self.sets)}

    def set_activity_exercise_sets(self, aid, payload):
        if not self.ignore_writes:
            self.put = copy.deepcopy(payload["exerciseSets"])


class LoggedSets(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.object(tools_activities.backups, "write_backup", return_value="(backup)")
        patcher.start()
        self.addCleanup(patcher.stop)

    def edit(self, changes, client=None, **kw):
        self.client = client or FakeSetsClient()
        return collect(tools_activities, self.client)["edit_logged_exercise_sets"](1, changes, **kw)

    def test_match_by_exercise_clear_weight_and_rest_duration(self):
        out = self.edit([{"match": "PULL_UP/BAND_ASSISTED_PULL_UP", "reps": 15},
                         {"set": 5, "weight_lb": None},
                         {"set": 1, "duration_s": 840}, {"set": 2, "duration_s": 240}])
        self.assertTrue(out["ok"], out)
        put = self.client.put
        self.assertEqual([put[2]["repetitionCount"], put[4]["repetitionCount"]], [15, 15])
        self.assertIsNone(put[4]["weight"])
        self.assertEqual((put[0]["duration"], put[1]["duration"]), (840.0, 240.0))

    def test_rest_set_only_takes_duration(self):
        out = self.edit([{"set": 2, "reps": 10}])
        self.assertFalse(out["ok"])
        self.assertIn("only duration_s", out["error"])

    def test_write_garmin_ignored_is_not_ok(self):
        out = self.edit([{"set": 3, "reps": 12}], client=FakeSetsClient(ignore_writes=True))
        self.assertFalse(out["ok"])
        self.assertTrue(out["readback_problems"])

    def test_preview_text_is_readable(self):
        out = self.edit([{"set": 1, "duration_s": 700}], dry_run=True)
        self.assertEqual(out["changes"], ["set 1: INDOOR_BIKE 11:00 no weight -> INDOOR_BIKE 11:40 no weight"])


class DailyAndWeight(unittest.TestCase):
    def test_unsynced_sleep_is_null(self):
        client = mock.Mock()
        client.get_sleep_data.return_value = {"dailySleepDTO": {"sleepTimeSeconds": None}}
        out = collect(tools_activities, client)["get_daily_metrics"]("2026-08-28")
        self.assertEqual((out["sleep"]["synced"], out["sleep"]["hours"]), (False, None))

    def test_profile_weight_echoes_dropped(self):
        client = mock.Mock()
        client.get_weigh_ins.return_value = {"dailyWeightSummaries": [{"summaryDate": "2026-11-20", "allWeightMetrics": [
            {"weight": 80000.0, "sourceType": "USER_SETTING", "timestampGMT": 1795145160000},
            {"weight": 80000.0, "sourceType": "USER_SETTING", "timestampGMT": 1795145161000},
            {"weight": 80000.0, "sourceType": "INDEX_SCALE", "timestampGMT": 1795155960000}]}]}
        out = collect(tools_activities, client)["get_weight"]("2026-11-20", "2026-11-20")
        self.assertEqual([r["source"] for r in out["weigh_ins"]], ["INDEX_SCALE"])
        self.assertEqual(out["weigh_ins"][0]["time_utc"], "2026-11-20T06:26Z")


class Calendar(unittest.TestCase):
    DEC = [{"id": 900001, "itemType": "weight", "date": "2026-12-08", "title": None},
           {"id": 5000001, "itemType": "workout", "date": "2026-12-08", "workoutId": 4000001,
            "title": "Speed 50s"},
           {"id": 6000001, "itemType": "activity", "date": "2026-12-08", "title": "Pool swim"}]

    def calendar(self, months, fail=(), **kw):
        class C:
            def get_scheduled_workouts(self, y, m):
                if (y, m) in fail:
                    raise TimeoutError("timed out")
                return {"calendarItems": months.get((y, m), [])}
        with mock.patch.object(garmin_mcp, "_get_client", return_value=C()):
            return garmin_mcp.get_training_calendar(**kw)

    def test_planned_workouts_only_and_other_items(self):
        out = self.calendar({(2026, 12): self.DEC}, start_date="2026-12-08", end_date="2026-12-08")
        self.assertEqual(out["count"], 1)
        self.assertEqual(out["scheduled"][0]["schedule_id"], 5000001)
        self.assertEqual([o["item_type"] for o in out["other_items"]], ["weight", "activity"])
        self.assertFalse(any("workout_id" in o for o in out["other_items"]))

    def test_failed_month_marks_result_incomplete(self):
        out = self.calendar({(2026, 12): self.DEC}, fail={(2027, 1)}, start_date="2026-12-08", end_date="2027-01-10")
        self.assertTrue(out["incomplete"])
        self.assertEqual(out["failed_months"][0]["month"], "2027-01")
        out = self.calendar({}, fail={(2027, 1)}, start_date="2027-01-01", end_date="2027-01-10")
        self.assertIn("error", out)

    def test_schedule_id_looked_up_when_garmin_returns_none(self):
        client = mock.Mock()
        client.schedule_workout.return_value = {}
        client.get_scheduled_workouts.return_value = {"calendarItems": [
            {"id": 77, "itemType": "workout", "date": "2026-12-08", "workoutId": 5}]}
        self.assertEqual(remote.schedule_on(client, 5, "2026-12-08"), {"date": "2026-12-08", "schedule_id": 77})
        client.get_scheduled_workouts.return_value = {"calendarItems": []}
        self.assertIn("warning", remote.schedule_on(client, 5, "2026-12-08"))

    def test_unschedule_unknown_id_is_not_found(self):
        class NotFound(Exception):
            pass
        client = mock.Mock()
        client.get_scheduled_workout_by_id.side_effect = NotFound("API Error 404")
        out = collect(tools_calendar, client)["unschedule_workout"]([123])
        self.assertFalse(out["ok"])
        self.assertTrue(out["results"][0]["not_found"])
        client.unschedule_workout.assert_not_called()


if __name__ == "__main__":
    unittest.main()
