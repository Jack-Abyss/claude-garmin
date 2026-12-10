"""Recorded-activity tools: interval analysis, HR series, daily metrics,
weight, and corrections to logged strength sets and activity text."""
from __future__ import annotations

import json
import statistics
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable

from . import backups
from .build import resolve_exercise
from .catalog import valid_exercises
from .intervals import interval_stats, is_rest_lap
from .remote import err, iso_date
from .spec import LB_TO_KG, METERS_PER, fmt_num, fmt_seconds


def _epoch(ts: str | None) -> float | None:
    if not ts:
        return None
    return datetime.fromisoformat(ts.replace("Z", "")[:19]).replace(tzinfo=timezone.utc).timestamp()


def _phases(client: Any, activity_id: int) -> list[tuple[float, float, str]]:
    """Garmin's split labels (warmup/active/rest/cooldown) as (start, end, phase)."""
    try:
        splits = (client.get_activity_typed_splits(int(activity_id)) or {}).get("splits") or []
    except Exception:
        return []
    out = []
    for s in splits:
        t0 = _epoch(s.get("startTimeGMT"))
        kind = str(s.get("type") or "")
        if t0 is None or not kind.startswith("INTERVAL_"):
            continue
        out.append((t0, t0 + float(s.get("elapsedDuration") or s.get("duration") or 0),
                    kind.removeprefix("INTERVAL_").lower()))
    return out


FEEL_LABELS = {0: "very weak", 25: "weak", 50: "normal", 75: "strong", 100: "very strong"}


def _set_text(s: dict[str, Any]) -> str:
    if s.get("setType") != "ACTIVE":
        return f"{str(s.get('setType') or 'rest').lower()} {fmt_seconds(s.get('duration') or 0)}"
    ex = (s.get("exercises") or [{}])[0]
    name = ex.get("category") or "unknown exercise"
    if ex.get("name"):
        name += f"/{ex['name']}"
    parts = [name]
    if s.get("repetitionCount") is not None:
        parts.append(f"{s['repetitionCount']} reps")
    elif s.get("duration"):
        parts.append(fmt_seconds(s["duration"]))
    w = s.get("weight")
    parts.append(f"{w / 1000 / LB_TO_KG:.1f} lb" if w is not None else "no weight")
    return " ".join(parts)


def register(tool: Callable, get_client: Callable[[], Any]) -> None:

    @tool(read=True)
    def get_interval_stats(activity_id: int, rep_distance: float = 0, include_laps: bool = False) -> dict[str, Any]:
        """Interval analysis of a recorded activity (pool swims especially).

        Uses Garmin's precise lap data (not the rounded swim summary). Finds the
        repeated work distance (or rep_distance, in the pool's unit for swims,
        meters otherwise) and returns every rep time, median, mean, best,
        worst, fade (mean of the last reps minus the first), per-set medians
        (sets split at long rests), stroke-count and HR medians, other blocks
        (e.g. drill or buoy reps), suspect laps (a length recorded as 75 in a
        50s set, a rep logged with no distance), work laps without distance
        (lap-button kicks), untimed gaps between laps, and the RPE / feel the
        athlete entered. Rests are wall-clock time from the end of a rep to the
        start of the next work lap (a paused watch hides time from lap
        durations); rest_laps_s is the sum of the rest laps. Laps Garmin labels
        warmup or cooldown are left out. include_laps=True adds the lap table.
        Compare sessions by MEDIAN: one fast or slow rep moves the mean.
        Activities without distance laps (indoor bike, strength) get a lap
        list by duration and heart rate.
        """
        try:
            client = get_client()
            act = client.get_activity(int(activity_id)) or {}
            summ = act.get("summaryDTO") or {}
            is_swim = summ.get("poolLength") is not None
            unit = ((summ.get("unitOfPoolLength") or {}).get("unitKey")) or "meter"
            per_m = METERS_PER.get(unit, 1.0) if is_swim else 1.0
            unit_lbl = ("yd" if unit == "yard" else "m") if is_swim else "m"
            phases = _phases(client, activity_id)
            laps_raw = (client.get_activity_splits(int(activity_id)) or {}).get("lapDTOs") or []
            laps: list[dict[str, Any]] = []
            gaps = []
            prev_end = None
            starts: list[float | None] = []
            first_t0 = _epoch((laps_raw[0] if laps_raw else {}).get("startTimeGMT"))
            for i, lap in enumerate(laps_raw):
                t0 = _epoch(lap.get("startTimeGMT"))
                starts.append(t0)
                if prev_end is not None and t0 is not None and t0 - prev_end > 3:
                    gaps.append({"before_lap": i + 1, "seconds": round(t0 - prev_end, 1)})
                if t0 is not None:
                    prev_end = t0 + (lap.get("duration") or 0)
                mid = t0 + (lap.get("duration") or 0) / 2 if t0 is not None else None
                phase = next((p for a, b, p in phases if mid is not None and a <= mid < b), None)
                laps.append({
                    "lap": i + 1, "distance": round((lap.get("distance") or 0) / per_m, 1),
                    "duration_s": round(lap.get("duration") or 0, 1),
                    "avg_hr": lap.get("averageHR"), "max_hr": lap.get("maxHR"),
                    "strokes": lap.get("totalNumberOfStrokes"), "step": lap.get("wktStepIndex"),
                    "phase": phase,
                    "start_offset_s": round(t0 - first_t0, 1) if t0 is not None and first_t0 is not None else None,
                })
            for i, lap in enumerate(laps):
                rest, j = 0.0, i + 1
                while j < len(laps) and is_rest_lap(laps[j]):
                    rest += laps[j]["duration_s"]
                    j += 1
                lap["rest_laps_s"] = round(rest, 1)
                end = starts[i] + lap["duration_s"] if starts[i] is not None else None
                if j < len(laps) and end is not None and starts[j] is not None:
                    lap["rest_after_s"] = round(max(starts[j] - end, rest), 1)  # wall clock
                else:
                    lap["rest_after_s"] = round(rest, 1)
            base: dict[str, Any] = {"activity_id": activity_id, "name": act.get("activityName")}
            if summ.get("directWorkoutRpe") is not None:
                base["rpe"] = round(summ["directWorkoutRpe"] / 10, 1)
            if summ.get("directWorkoutFeel") is not None:
                base["feel"] = FEEL_LABELS.get(int(summ["directWorkoutFeel"]), summ["directWorkoutFeel"])
            if not any(lap["distance"] for lap in laps):
                durations = [lap["duration_s"] for lap in laps]
                return {**base, "note": "no distance laps; showing laps by duration and heart rate",
                        "lap_count": len(laps),
                        "median_lap_s": round(statistics.median(durations), 1) if durations else None,
                        "laps": [{k: lap[k] for k in ("lap", "duration_s", "avg_hr", "max_hr", "phase")}
                                 for lap in laps]}
            out = {**base, "pool": f"{fmt_num(float(summ.get('poolLength') or 0))} {unit_lbl}" if is_swim else None,
                   **interval_stats(laps, unit_lbl, rep_distance or None), "untimed_gaps": gaps}
            if include_laps:
                out["laps"] = laps
            return out
        except Exception as e:
            return err(e)

    @tool(read=True)
    def get_activity_hr_series(activity_id: int, bucket_seconds: int = 60) -> dict[str, Any]:
        """Heart-rate time series for an activity, averaged into buckets
        (default 1 minute), plus where the max occurred and data-quality stats
        (dropout %, sudden jumps of 15+ bpm, long flat runs) to judge whether
        wrist HR can be trusted for that session."""
        try:
            d = get_client().get_activity_details(int(activity_id), maxchart=4000) or {}
            keys = [m.get("key") for m in d.get("metricDescriptors") or []]
            if "directHeartRate" not in keys or "directTimestamp" not in keys:
                return {"activity_id": activity_id, "error": "no heart-rate series for this activity"}
            ti, hi = keys.index("directTimestamp"), keys.index("directHeartRate")
            rows = [(r["metrics"][ti] / 1000.0, r["metrics"][hi]) for r in d.get("activityDetailMetrics") or []]
            if not rows:
                return {"activity_id": activity_id, "error": "empty series"}
            bucket = max(5, bucket_seconds)
            t0 = rows[0][0]
            valid = [(t, h) for t, h in rows if h]
            buckets: dict[int, list[float]] = {}
            for t, h in valid:
                buckets.setdefault(int((t - t0) // bucket), []).append(h)
            series = [{"t": fmt_seconds(k * bucket), "avg_hr": round(statistics.mean(v))}
                      for k, v in sorted(buckets.items())]
            hr = [h for _, h in valid]
            jumps = sum(1 for a, b in zip(hr, hr[1:]) if abs(a - b) >= 15)
            flat, run = 0, 1
            for a, b in zip(hr, hr[1:]):
                run = run + 1 if a == b else 1
                if run == 20:
                    flat += 1
            peak_t, peak = max(valid, key=lambda r: r[1])
            return {"activity_id": activity_id, "samples": len(rows),
                    "avg_hr": round(statistics.mean(hr)), "max_hr": peak, "max_at": fmt_seconds(peak_t - t0),
                    "quality": {"dropout_pct": round(100 * (len(rows) - len(valid)) / len(rows), 1),
                                "jumps_15bpm_per_100": round(100 * jumps / max(1, len(hr)), 2),
                                "flat_runs_20": flat},
                    "bucket_seconds": bucket, "series": series}
        except Exception as e:
            return err(e)

    @tool(read=True)
    def get_daily_metrics(day: str = "") -> dict[str, Any]:
        """Sleep, HRV, training readiness (including the morning reading), body
        battery and resting HR for any date (default today). get_recovery only
        covers today; use this for "how did I sleep before Tuesday's session"
        or day-by-day checks. Readiness can have several readings per day;
        all are listed with their times."""
        try:
            client = get_client()
            d = iso_date(day) if day else date.today().isoformat()
            out: dict[str, Any] = {"date": d}

            def section(name: str, fn: Callable[[], Any]) -> None:
                try:
                    out[name] = fn()
                except Exception:
                    out[name] = None

            def sleep() -> dict[str, Any]:
                s = (client.get_sleep_data(d) or {}).get("dailySleepDTO") or {}
                if not s.get("sleepTimeSeconds"):
                    # nothing recorded yet: the watch has not synced the night
                    return {"synced": False, "hours": None, "score": None, "deep_min": None,
                            "light_min": None, "rem_min": None, "awake_min": None}

                def mins(key: str) -> int | None:
                    return round(s[key] / 60) if s.get(key) is not None else None
                return {"synced": True, "hours": round(s["sleepTimeSeconds"] / 3600, 2),
                        "score": ((s.get("sleepScores") or {}).get("overall") or {}).get("value"),
                        "deep_min": mins("deepSleepSeconds"), "light_min": mins("lightSleepSeconds"),
                        "rem_min": mins("remSleepSeconds"), "awake_min": mins("awakeSleepSeconds")}

            def hrv() -> dict[str, Any]:
                h = (client.get_hrv_data(d) or {}).get("hrvSummary") or {}
                return {"last_night_avg": h.get("lastNightAvg"), "weekly_avg": h.get("weeklyAvg"),
                        "status": h.get("status")}

            def readiness() -> list[dict[str, Any]]:
                recs = client.get_training_readiness(d) or []
                recs = recs if isinstance(recs, list) else [recs]
                return [{"time": r.get("timestampLocal"), "score": r.get("score"), "level": r.get("level"),
                         "feedback": r.get("feedbackShort"),
                         "recovery_time_hours": round((r.get("recoveryTime") or 0) / 60, 1)}
                        for r in recs if isinstance(r, dict)]

            def morning() -> dict[str, Any] | None:
                r = client.get_morning_training_readiness(d)
                if not isinstance(r, dict):
                    return None
                return {k: r.get(k) for k in ("score", "level", "feedbackShort", "feedbackLong",
                                              "sleepScore", "hrvFactorFeedback", "recoveryTimeFactorFeedback",
                                              "acwrFactorFeedback")}

            def body() -> dict[str, Any]:
                st = client.get_stats_and_body(d) or {}
                return {"body_battery_highest": st.get("bodyBatteryHighestValue"),
                        "body_battery_lowest": st.get("bodyBatteryLowestValue"),
                        "body_battery_most_recent": st.get("bodyBatteryMostRecentValue"),
                        "resting_hr": st.get("restingHeartRate"),
                        "stress_avg": st.get("averageStressLevel")}

            section("sleep", sleep)
            section("hrv", hrv)
            section("readiness", readiness)
            section("morning_readiness", morning)
            section("body", body)
            return out
        except Exception as e:
            return err(e)

    @tool(read=True)
    def get_weight(start_date: str = "", end_date: str = "") -> dict[str, Any]:
        """Weigh-ins (scale or manual) between two dates, default the last 30
        days, in kg and lb, with time, source and body-fat % when the scale
        measured it. Profile-weight echoes (source USER_SETTING with the same
        weight as a real weigh-in that day) and duplicate rows are dropped."""
        try:
            client = get_client()
            end = iso_date(end_date) if end_date else date.today().isoformat()
            start = iso_date(start_date) if start_date else (date.fromisoformat(end) - timedelta(days=30)).isoformat()
            raw = client.get_weigh_ins(start, end) or {}
            rows = []
            dropped = 0
            for day in raw.get("dailyWeightSummaries") or []:
                metrics = [w for w in day.get("allWeightMetrics") or [day.get("latestWeight") or {}] if w.get("weight")]
                real = {round(w["weight"]) for w in metrics if w.get("sourceType") != "USER_SETTING"}
                seen = set()
                for wgt in metrics:
                    g = wgt["weight"]
                    echo = wgt.get("sourceType") == "USER_SETTING"
                    # profile-weight echoes carry no real time: dedupe them by value
                    key = (round(g), wgt.get("sourceType"), wgt.get("bodyFat"),
                           None if echo else wgt.get("timestampGMT"))
                    if (echo and round(g) in real) or key in seen:
                        dropped += 1
                        continue
                    seen.add(key)
                    ts = wgt.get("timestampGMT") or wgt.get("date")
                    when = (datetime.fromtimestamp(ts / 1000, tz=timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
                            if isinstance(ts, (int, float)) and ts > 1e11 else None)
                    rows.append({"date": day.get("summaryDate"), "time_utc": when, "kg": round(g / 1000, 2),
                                 "lb": round(g / 1000 / LB_TO_KG, 1),
                                 "body_fat_pct": wgt.get("bodyFat") or None, "source": wgt.get("sourceType")})
            rows.sort(key=lambda r: (r["date"] or "", r["time_utc"] or ""))
            out = {"start": start, "end": end, "count": len(rows), "weigh_ins": rows}
            if dropped:
                out["dropped_duplicates"] = dropped
            return out
        except Exception as e:
            return err(e)

    @tool(read=False, destructive=True)
    def edit_logged_exercise_sets(activity_id: int, changes: list[dict[str, Any]],
                                  dry_run: bool = False) -> dict[str, Any]:
        """Correct the sets recorded in a completed strength activity.

        Pick sets with "set": the set's "order" from get_strength_session
        (counted over all sets, rests included), or with "match":
        "CATEGORY/NAME" (or just "CATEGORY") for every active set of that
        exercise. Each change: {"set": 5, "exercise": "CATEGORY/NAME",
        "reps": 12, "weight_lb": 55 | "weight_kg": 25, "duration_s": 40},
        {"match": "PULL_UP/BAND_ASSISTED_PULL_UP", "reps": 15},
        {"set": 5, "weight_lb": null} (removes a logged weight) or
        {"set": 5, "delete": true}. Rest sets accept only duration_s (to move
        time between a set and the rest after it). Logged weights cannot be
        negative (Garmin rejects them), so for assisted machines log the net
        load. Garmin replaces all sets at once; the original is backed up
        first and the result is read back and checked."""
        try:
            client = get_client()
            current = client.get_activity_exercise_sets(int(activity_id)) or {}
            sets = json.loads(json.dumps(current.get("exerciseSets") or []))
            catalog = valid_exercises()
            log: list[str] = []
            to_delete = set()
            expected: dict[int, dict[str, Any]] = {}

            def targets(ch: dict[str, Any]) -> list[int]:
                sel = ch.get("match")
                if sel is not None and "set" in ch:
                    raise ValueError("give either 'set' or 'match', not both")
                if sel is not None and ch.get("delete"):
                    raise ValueError("delete takes one 'set' at a time, not a 'match'")
                if sel is not None:
                    cat, _, name = str(sel).upper().partition("/")
                    hits = [k for k, st in enumerate(sets) if st.get("setType") == "ACTIVE" and any(
                        ex.get("category") == cat and (not name or ex.get("name") == name)
                        for ex in (st.get("exercises") or [])[:1])]
                    if not hits:
                        raise ValueError(f"no active set of {sel}")
                    return hits
                if "set" not in ch:
                    raise ValueError("each change needs 'set' (get_strength_session order) or 'match'")
                n = int(ch["set"])
                if not 1 <= n <= len(sets):
                    raise ValueError(f"set {n} out of range (1-{len(sets)}, as get_strength_session's order)")
                return [n - 1]

            for ch in changes:
                for k in targets(ch):
                    s = sets[k]
                    n = k + 1
                    before = _set_text(s)
                    if s.get("setType") != "ACTIVE":
                        extra = set(ch) - {"set", "duration_s"}
                        if extra or ch.get("duration_s") is None:
                            raise ValueError(f"set {n} is a {str(s.get('setType')).lower()} set; "
                                             "only duration_s can change on it")
                    if ch.get("delete"):
                        to_delete.add(id(s))
                        log.append(f"set {n}: delete ({before})")
                        continue
                    if ch.get("exercise"):
                        c, nm = resolve_exercise(ch["exercise"], catalog)
                        s["exercises"] = [{"category": c, "name": nm, "probability": 100.0}]
                    if ch.get("reps") is not None:
                        s["repetitionCount"] = int(ch["reps"])
                    for key, factor in (("weight_lb", LB_TO_KG * 1000), ("weight_kg", 1000)):
                        if key in ch:
                            s["weight"] = None if ch[key] is None else round(float(ch[key]) * factor, 1)
                    if s.get("weight") is not None and s["weight"] < 0:
                        raise ValueError(f"set {n}: logged weight cannot be negative; log the net load")
                    if ch.get("duration_s") is not None:
                        if float(ch["duration_s"]) <= 0:
                            raise ValueError(f"set {n}: duration_s must be > 0")
                        s["duration"] = float(ch["duration_s"])
                    expected[k] = {f: s.get(f) for f in ("repetitionCount", "weight", "duration")}
                    log.append(f"set {n}: {before} -> {_set_text(s)}")
            kept = [s for s in sets if id(s) not in to_delete]
            for s in kept:
                s["activityId"] = int(activity_id)
                for ex in s.get("exercises") or []:
                    ex["activityId"] = int(activity_id)
            if dry_run:
                return {"dry_run": True, "changes": log}
            backup = backups.write_backup("activity", activity_id, current, "exercise-sets")
            client.set_activity_exercise_sets(int(activity_id), {"activityId": int(activity_id), "exerciseSets": kept})
            after = (client.get_activity_exercise_sets(int(activity_id)) or {}).get("exerciseSets") or []
            problems = []
            if len(after) != len(kept):
                problems.append(f"Garmin has {len(after)} sets, expected {len(kept)}")
            else:
                old_to_new = {id(s): i for i, s in enumerate(kept)}
                for k, want in expected.items():
                    if id(sets[k]) not in old_to_new:
                        continue
                    got = after[old_to_new[id(sets[k])]]
                    for f, v in want.items():
                        g = got.get(f)
                        # reps exact; grams and seconds within Garmin's rounding
                        tol = 0.0 if f == "repetitionCount" else max(1.0, abs(float(v or 0)) * 0.001)
                        if f == "weight" and not g and not v:   # cleared: Garmin may store None or 0
                            continue
                        same = (g is None and v is None) or (
                            g is not None and v is not None and abs(float(g) - float(v)) <= tol)
                        if not same:
                            problems.append(f"set {k + 1}: {f} is {g}, expected {v}")
            out = {"ok": not problems, "changes": log, "backup": backup,
                   "active_sets_now": len([s for s in after if s.get("setType") == "ACTIVE"])}
            if problems:
                out["written"] = True
                out["error"] = ("the sets were written, but Garmin did not store every change "
                                "(see readback_problems); the backup has the original")
                out["readback_problems"] = problems
            return out
        except Exception as e:
            return err(e)

    @tool(read=False, destructive=True, idempotent=True)
    def update_activity(activity_id: int, name: str = "", description: str | None = None) -> dict[str, Any]:
        """Rename a recorded activity and/or set its notes (description).
        Leave name empty to keep it; description "" clears the notes."""
        try:
            client = get_client()
            act = client.get_activity(int(activity_id)) or {}
            old = {"name": act.get("activityName"),
                   "description": (act.get("summaryDTO") or {}).get("description") or act.get("description")}
            if not name and description is None:
                return {"ok": False, "error": "pass name and/or description"}
            if name:
                client.set_activity_name(str(activity_id), name)
            if description is not None:
                client.set_activity_description(str(activity_id), description)
            return {"ok": True, "activity_id": activity_id, "before": old,
                    "after": {"name": name or old["name"],
                              "description": description if description is not None else old["description"]}}
        except Exception as e:
            return err(e)
