"""Interval analysis of recorded laps: reps, sets, median, fade."""
from __future__ import annotations

import statistics
from typing import Any

from .spec import fmt_num, fmt_seconds

# ---------------------------------------------------------------------------
# Interval analysis (activity laps)
# ---------------------------------------------------------------------------

SKIP_PHASES = {"warmup", "cooldown"}
REST_PHASES = {"rest", "recovery"}
# Within-run rests that differ from the main set's by more than this factor
# mark a different set (e.g. buoy 50s on 20 s rest before 12x50 on 60 s).
REST_PATTERN_FACTOR = 1.6


def _dist(lap: dict[str, Any]) -> float:
    return float(lap.get("distance") or 0)


def is_work_lap(lap: dict[str, Any]) -> bool:
    """A lap with distance that is not labelled rest / recovery (jog recoveries)."""
    return _dist(lap) > 0 and lap.get("phase") not in REST_PHASES


def is_rest_lap(lap: dict[str, Any]) -> bool:
    """Zero-distance (or rest-labelled) lap that counts as rest. A zero-distance
    lap labelled active (a lap-button kick or drill) is work, not rest."""
    if lap.get("phase") in REST_PHASES:
        return True
    return _dist(lap) == 0 and lap.get("phase") != "active"


def interval_stats(laps: list[dict[str, Any]], unit: str, rep_distance: float | None = None,
                   set_break_factor: float = 1.8) -> dict[str, Any]:
    """Medians/fade for repeated work laps.

    ``laps``: dicts with distance (in ``unit``), duration_s, avg_hr, max_hr,
    strokes, rest_after_s and optionally step (workout step index) and phase
    (warmup / active / rest / recovery / cooldown). Reps are work laps of
    ``rep_distance`` (default: the most common work distance).

    Reps form BLOCKS: a new block starts at work of another distance between
    reps (e.g. 4x25 builds between buoy 50s and the main 12x50) or, when step
    indices are known, at a run of reps whose rests follow a clearly different
    pattern. A single odd lap between reps of one set (a 50 recorded as 75) is
    reported in ``suspect_laps`` instead of splitting the set; the same odd
    distance between every rep is a recovery (run jogs). Inside a block, a rest
    longer than ``set_break_factor`` x the block's median rest starts a new SET.
    Headline stats describe the main block (the one with most reps).
    """
    def counted(lap: dict[str, Any]) -> bool:
        return is_work_lap(lap) and lap.get("phase") not in SKIP_PHASES

    def lap_rest(r: dict[str, Any]) -> float:
        # set breaks and rest patterns follow the recorded rest laps (the
        # prescribed rest), not wall-clock time that also contains pauses
        return r.get("rest_laps_s", r.get("rest_after_s")) or 0

    work = [lap for lap in laps if counted(lap) and lap.get("duration_s") is not None]
    if not work:
        return {"error": "no work laps"}
    if rep_distance is None:
        counts: dict[float, int] = {}
        for lap in work:
            counts[round(_dist(lap))] = counts.get(round(_dist(lap)), 0) + 1
        rep_distance = max(counts, key=lambda d: (counts[d], -d))
    tol = max(1.0, rep_distance * 0.03)

    def is_rep(lap: dict[str, Any]) -> bool:
        return counted(lap) and abs(_dist(lap) - rep_distance) <= tol

    excluded: list[dict[str, Any]] = [
        {"duration_s": round(lap.get("duration_s") or 0, 1), "why": f"{lap['phase']} (Garmin phase label)"}
        for lap in laps if lap.get("phase") in SKIP_PHASES and abs(_dist(lap) - rep_distance) <= tol]
    suspect: list[dict[str, Any]] = []
    idx = []
    for i, lap in enumerate(laps):
        if not is_rep(lap):
            continue
        if lap.get("duration_s") is None:
            suspect.append({"lap": lap.get("lap", i + 1), "why": "rep with no recorded time"})
            continue
        idx.append(i)
    if not idx:
        return {"error": f"no laps of {rep_distance} {unit}"}
    rep_steps = {laps[i].get("step") for i in idx} - {None}

    # --- gaps between consecutive reps: same block, or a block boundary?
    gaps = []
    for a, b in zip(idx, idx[1:]):
        between = [lap for lap in laps[a + 1:b] if is_work_lap(lap)]
        gaps.append(between)
    single_counts: dict[float, int] = {}
    for between in gaps:
        if len(between) == 1:
            single_counts[round(_dist(between[0]))] = single_counts.get(round(_dist(between[0])), 0) + 1
    recovery_laps = 0
    split_after = []
    for k, between in enumerate(gaps):
        if not between:
            split_after.append(False)
            continue
        if len(between) == 1:
            odd = between[0]
            if single_counts[round(_dist(odd))] >= max(2, len(gaps) // 2):  # between most reps: recovery
                recovery_laps += 1
                split_after.append(False)
                continue
            steps = {laps[idx[k]].get("step"), laps[idx[k + 1]].get("step"), odd.get("step")}
            near = abs(_dist(odd) - rep_distance) < rep_distance   # a 25 or 75 in a 50 set, not a 100 or 200
            if near and (None in steps or len(steps) == 1):  # one-off odd length inside the set
                suspect.append({"lap": odd.get("lap"), "distance": f"{fmt_num(_dist(odd))} {unit}",
                                "duration_s": round(odd.get("duration_s") or 0, 1),
                                "why": "odd distance inside the set (split or merged length?); not counted"})
                split_after.append(False)
                continue
        split_after.append(True)

    # --- runs of the same workout step whose rest pattern differs from the
    # largest run are a different set (buoy 50s right before the main 50s)
    reps = [laps[i] for i in idx]
    if rep_steps and all(r.get("step") is not None for r in reps):
        runs: list[list[int]] = [[0]]
        for k in range(1, len(reps)):
            if reps[k].get("step") == reps[k - 1].get("step") and not split_after[k - 1]:
                runs[-1].append(k)
            else:
                runs.append([k])

        def run_rest(run: list[int]) -> float | None:
            rs = [lap_rest(reps[k]) for k in run[:-1]]
            return statistics.median(rs) if rs else None

        ref = max(runs, key=len)
        ref_rest = run_rest(ref)
        if ref_rest:
            for run in runs:
                rr = run_rest(run)
                if run is ref or rr is None or not rr:
                    continue
                if max(rr, ref_rest) / min(rr, ref_rest) > REST_PATTERN_FACTOR:
                    if run[0] > 0:
                        split_after[run[0] - 1] = True
                    if run[-1] < len(reps) - 1:
                        split_after[run[-1]] = True

    blocks: list[list[dict[str, Any]]] = [[reps[0]]]
    for k in range(1, len(reps)):
        if split_after[k - 1]:
            blocks.append([])
        blocks[-1].append(reps[k])

    def to_sets(block: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
        rs = [lap_rest(r) for r in block[:-1]]
        med = statistics.median(rs) if rs else 0
        sets: list[list[dict[str, Any]]] = [[block[0]]]
        for prev, cur in zip(block, block[1:]):
            if med and lap_rest(prev) > med * set_break_factor:
                sets.append([])
            sets[-1].append(cur)
        return sets

    main_i = max(range(len(blocks)), key=lambda b: (len(blocks[b]), b))
    main_sets = to_sets(blocks[main_i])
    # A lone rep from a different workout step (e.g. a 100 cool-down after
    # 12x100) is not part of the set: drop it when step indices are known.
    steps_seen = [r.get("step") for st in main_sets for r in st]
    if all(x is not None for x in steps_seen):
        step_counts = {x: steps_seen.count(x) for x in steps_seen}
        if max(step_counts.values()) >= 3:
            keep_sets = []
            for st in main_sets:
                kept = [r for r in st if step_counts[r.get("step")] > 1]
                excluded += [{"duration_s": round(r["duration_s"], 1),
                              "why": "lone rep from a different workout step"}
                             for r in st if step_counts[r.get("step")] == 1]
                if kept:
                    keep_sets.append(kept)
            main_sets = keep_sets or main_sets
    main = [r for st in main_sets for r in st]

    # Zero-distance laps inside the main block that are not rests.
    untimed_work: list[dict[str, Any]] = []
    main_ids = {id(r) for r in main}
    pos = [i for i in idx if id(laps[i]) in main_ids]
    main_steps = {r.get("step") for r in main} - {None}
    if pos:
        for i in range(pos[0] + 1, pos[-1]):
            lap = laps[i]
            if _dist(lap) > 0 or id(lap) in main_ids:
                continue
            row = {"lap": lap.get("lap", i + 1), "duration_s": round(lap.get("duration_s") or 0, 1)}
            rep_med = statistics.median(r["duration_s"] for r in main)
            if (lap.get("phase") not in REST_PHASES and lap.get("step") is not None
                    and lap.get("step") in main_steps
                    and 0.6 * rep_med <= (lap.get("duration_s") or 0) <= 1.6 * rep_med):
                suspect.append({**row, "why": "suspected missed rep: no distance recorded, but it is "
                                              "the same workout step as the reps"})
            elif lap.get("phase") == "active":
                untimed_work.append({**row, "why": "labelled active with no distance (lap-button kick "
                                                   "or drill?); not counted as rest"})

    times = [r["duration_s"] for r in main]
    n_end = min(4, len(times) // 3) if len(times) >= 4 else 0
    n_end = max(2, n_end) if n_end else 0
    strokes = [r["strokes"] for r in main if r.get("strokes")]
    hrs = [r["avg_hr"] for r in main if r.get("avg_hr")]
    main_rests = [r.get("rest_after_s") or 0 for r in main[:-1]]

    def set_row(st: list[dict[str, Any]]) -> dict[str, Any]:
        ts = [r["duration_s"] for r in st]
        return {"reps": len(ts), "median": fmt_seconds(statistics.median(ts)),
                "median_s": round(statistics.median(ts), 2), "times": [round(t, 1) for t in ts]}

    out: dict[str, Any] = {
        "rep_distance": f"{fmt_num(rep_distance)} {unit}",
        "reps": len(main),
        "times": [round(t, 1) for t in times],
        "median": fmt_seconds(statistics.median(times)),
        "median_s": round(statistics.median(times), 2),
        "mean": fmt_seconds(statistics.mean(times)),
        "mean_s": round(statistics.mean(times), 2),
        "best": fmt_seconds(min(times)),
        "worst": fmt_seconds(max(times)),
        "median_pace_per_100": fmt_seconds(statistics.median(times) / rep_distance * 100) if rep_distance else None,
        "fade_s": round(statistics.mean(times[-n_end:]) - statistics.mean(times[:n_end]), 2) if n_end else None,
        "fade_note": (f"mean of last {n_end} reps minus mean of first {n_end} (positive = slowed down)"
                      if n_end else "fewer than 4 reps: no fade"),
        "sets": [set_row(st) for st in main_sets if st],
        "excluded_reps": excluded,
        "suspect_laps": suspect,
        "untimed_work": untimed_work,
        "other_blocks": [{"reps": len(b), "times": [round(r["duration_s"], 1) for r in b]}
                         for k, b in enumerate(blocks) if k != main_i],
        "rest_median_s": round(statistics.median(main_rests), 1) if main_rests else None,
        "strokes_median": statistics.median(strokes) if strokes else None,
        "strokes_range": [min(strokes), max(strokes)] if strokes else None,
        "avg_hr_median": statistics.median(hrs) if hrs else None,
    }
    if recovery_laps:
        out["recovery_laps"] = recovery_laps
    if len(main_steps) > 1:
        by_step: dict[str, Any] = {}
        for s in sorted(main_steps):
            ts = [r["duration_s"] for r in main if r.get("step") == s]
            by_step[str(s)] = {"reps": len(ts), "median": fmt_seconds(statistics.median(ts)),
                               "median_s": round(statistics.median(ts), 2)}
        out["by_step"] = by_step
    return out
