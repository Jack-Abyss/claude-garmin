"""Describe, summarise and validate workouts (what the watch will do)."""
from __future__ import annotations

from typing import Any

from .spec import (
    LB_TO_KG,
    METERS_PER,
    PACE_PER_METERS,
    SWIM_INSTRUCTIONS,
    WATCH_TEXT_LIMIT,
    BuildContext,
    fmt_num,
    fmt_seconds,
    swim_pace_per,
    workout_context,
)
from .tree import iter_steps, segment_steps

# ---------------------------------------------------------------------------
# Inspection
# ---------------------------------------------------------------------------

def describe_end(step: dict[str, Any], ctx: BuildContext | None = None) -> str:
    cond = (step.get("endCondition") or {}).get("conditionTypeKey")
    val = step.get("endConditionValue")
    if step.get("type") == "RepeatGroupDTO":
        return f"x{step.get('numberOfIterations') or fmt_num(val or 0)}"
    if cond == "lap.button":
        return "lap button"
    if cond in ("time", "fixed.rest"):
        return fmt_seconds(val) or "?"
    if cond == "reps":
        return f"{fmt_num(val or 0)} reps"
    if cond == "distance":
        unit = (step.get("preferredEndConditionUnit") or {}).get("unitKey")
        if ctx is not None and ctx.is_swim:
            return f"{fmt_num(val or 0)} {'yd' if (unit or ctx.pool_unit) == 'yard' else 'm'}"
        if unit in ("kilometer", "mile"):
            return f"{(val or 0) / METERS_PER[unit]:.2f} {'km' if unit == 'kilometer' else 'mi'}"
        if unit == "yard":
            return f"{fmt_num((val or 0) / 0.9144)} yd"
        return f"{fmt_num(val or 0)} m"
    if cond == "calories":
        return f"{fmt_num(val or 0)} kcal"
    return f"{cond} {val}"


def is_bodyweight_sentinel(step: dict[str, Any]) -> bool:
    """Garmin's older editor marked bodyweight steps with -1 lb (stored as -0.9987);
    watches then ask for a weight on those steps."""
    w = step.get("weightValue")
    if w is None:
        return False
    in_kg = (step.get("weightUnit") or {}).get("unitKey") == "kilogram"
    return abs(float(w) - (-LB_TO_KG if in_kg else -1.0)) < 0.01


def describe_target(step: dict[str, Any], ctx: BuildContext | None = None) -> str | None:
    key = (step.get("targetType") or {}).get("workoutTargetTypeKey")
    lo, hi, zone = step.get("targetValueOne"), step.get("targetValueTwo"), step.get("zoneNumber")
    if not key or key == "no.target":
        return None
    if zone:
        return f"{key} zone {zone}"
    if key in ("pace.zone", "speed.zone") and lo and hi and ctx is not None and ctx.is_swim:
        per = swim_pace_per(ctx.pool_unit)
        m = PACE_PER_METERS[per]
        return f"pace {fmt_seconds(m / hi)}-{fmt_seconds(m / lo)} /{per} ({lo:.3f}-{hi:.3f} m/s)"
    if key in ("heart.rate.zone", "power.zone", "cadence") and lo is not None and hi is not None:
        label, suffix = {"heart.rate.zone": ("HR", " bpm"), "power.zone": ("power", " W"),
                         "cadence": ("cadence", "")}[key]
        return f"{label} {fmt_num(lo)}-{fmt_num(hi)}{suffix}"
    if key in ("pace.zone", "speed.zone") and lo and hi:
        return f"pace {fmt_seconds(1000 / hi)}-{fmt_seconds(1000 / lo)} /km ({lo:.3f}-{hi:.3f} m/s)"
    if key == "swim.instruction" and lo:
        name = {v: k for k, v in SWIM_INSTRUCTIONS.items()}.get(int(lo), lo)
        return f"swim intensity {name}"
    return f"{key} {lo}-{hi}"


def step_weight(step: dict[str, Any]) -> str | None:
    w = step.get("weightValue")
    if w is None:
        return None
    unit = (step.get("weightUnit") or {}).get("unitKey") or "pound"
    if unit == "kilogram":
        return f"{w:.1f} kg"
    # Garmin stores kilograms internally; pound values read back as 76.9986...
    return f"{round(w, 1):g} lb"


def describe_step(step: dict[str, Any], ctx: BuildContext | None = None) -> str:
    if step.get("type") == "RepeatGroupDTO":
        return f"repeat x{step.get('numberOfIterations')} ({len(step.get('workoutSteps') or [])} steps)"
    parts = [(step.get("stepType") or {}).get("stepTypeKey") or "?", describe_end(step, ctx)]
    if step.get("category"):
        parts.append(f"{step['category']}/{step.get('exerciseName') or ''}")
    w = step_weight(step)
    if w is not None:
        parts.append(w)
    t = describe_target(step, ctx)
    if t:
        parts.append(t)
    if step.get("description"):
        parts.append(f"\"{step['description']}\"")
    return " ".join(str(p) for p in parts)


def inspect_tree(workout: dict[str, Any]) -> list[dict[str, Any]]:
    ctx = workout_context(workout, None)
    rows = []
    for path, s, _, _ in iter_steps(segment_steps(workout)):
        if s.get("type") == "RepeatGroupDTO":
            rows.append({"path": path, "kind": "repeat", "iterations": s.get("numberOfIterations"),
                         "children": len(s.get("workoutSteps") or [])})
            continue
        stroke = (s.get("strokeType") or {}).get("strokeTypeKey")
        equip = (s.get("equipmentType") or {}).get("equipmentTypeKey")
        row = {
            "path": path,
            "kind": "step",
            "type": (s.get("stepType") or {}).get("stepTypeKey"),
            "end": describe_end(s, ctx),
            "target": describe_target(s, ctx),
            "exercise": f"{s['category']}/{s.get('exerciseName') or ''}" if s.get("category") else None,
            "weight": step_weight(s),
            "stroke": stroke if ctx.is_swim else None,
            "equipment": equip,
            "description": s.get("description"),
        }
        rows.append({k: v for k, v in row.items() if v is not None})
    return rows


def _flat_totals(steps: list[dict[str, Any]], ctx: BuildContext, mult: int = 1) -> tuple[float, float, int, bool]:
    """(distance in pool/m units, known seconds, steps with unknown duration, has_unknown)."""
    dist = 0.0
    secs = 0.0
    unknown = 0
    for s in steps:
        if s.get("type") == "RepeatGroupDTO":
            d, t, u, _ = _flat_totals(s.get("workoutSteps") or [], ctx, mult * int(s.get("numberOfIterations") or 1))
            dist += d
            secs += t
            unknown += u
            continue
        cond = (s.get("endCondition") or {}).get("conditionTypeKey")
        val = float(s.get("endConditionValue") or 0)
        if cond == "distance":
            dist += val * mult
            unknown += mult
        elif cond in ("time", "fixed.rest"):
            secs += val * mult
        else:
            unknown += mult
    return dist, secs, unknown, unknown > 0


def workout_summary(workout: dict[str, Any]) -> dict[str, Any]:
    ctx = workout_context(workout, None)
    dist, secs, unknown, _ = _flat_totals(segment_steps(workout), ctx)
    out: dict[str, Any] = {
        "workout_id": workout.get("workoutId"),
        "name": workout.get("workoutName"),
        "sport": ctx.sport,
        "description": workout.get("description"),
        "timed_steps_total": fmt_seconds(secs),
        "steps_without_fixed_time": unknown,
    }
    if ctx.is_swim:
        out["pool"] = f"{fmt_num(float(workout.get('poolLength') or 0))} {'yd' if ctx.pool_unit == 'yard' else 'm'}"
        out["total_distance"] = f"{fmt_num(dist)} {'yd' if ctx.pool_unit == 'yard' else 'm'}"
    elif dist:
        out["total_distance_m"] = round(dist)
    est = workout.get("estimatedDurationInSecs")
    if est:
        out["garmin_estimated_duration"] = fmt_seconds(est)
    return out


def is_lap_rest(step: dict[str, Any]) -> bool:
    return (step.get("stepType") or {}).get("stepTypeKey") == "rest" \
        and (step.get("endCondition") or {}).get("conditionTypeKey") == "lap.button"


def validate_workout(workout: dict[str, Any], catalog: dict[str, set[str]] | None = None) -> list[str]:
    """Warnings for patterns that misbehave on the watch."""
    ctx = workout_context(workout, None)
    warns: list[str] = []
    long_text: list[str] = []
    no_weight: list[str] = []
    sentinel: list[str] = []
    unmeasurable: list[str] = []
    steps = segment_steps(workout)
    for path, s, parent, i in iter_steps(steps):
        if s.get("type") == "RepeatGroupDTO":
            kids = s.get("workoutSteps") or []
            if not kids:
                warns.append(f"step {path}: empty repeat group")
            elif ((kids[-1].get("stepType") or {}).get("stepTypeKey") == "rest"
                  and s.get("skipLastRestStep") is not False):
                if i + 1 >= len(parent) or (parent[i + 1].get("stepType") or {}).get("stepTypeKey") != "rest":
                    warns.append(
                        f"step {path}: watches skip the last rest of a repeat group's final round; if you need a "
                        "rest after the group, add a separate rest step after it")
            continue
        if is_lap_rest(s) and i > 0 and is_lap_rest(parent[i - 1]):
            warns.append(f"step {path}: two press-LAP rests in a row; the second needs an extra LAP press")
        desc = s.get("description") or ""
        if not isinstance(desc, str):
            warns.append(f"step {path}: description is not text ({desc!r})"[:200])
            desc = str(desc)
        if len(desc) > WATCH_TEXT_LIMIT:
            long_text.append(path)
        if s.get("category") and catalog is not None:
            cat, name = s["category"], s.get("exerciseName")
            if cat not in catalog:
                warns.append(f"step {path}: unknown exercise category {cat}")
            elif name and name not in catalog[cat]:
                warns.append(f"step {path}: {name} is not in {cat}; Garmin will store a blank name")
        if ctx.is_strength and s.get("category") and s.get("weightValue") is None \
                and (s.get("endCondition") or {}).get("conditionTypeKey") in ("reps", "time"):
            no_weight.append(path)
        if is_bodyweight_sentinel(s):
            sentinel.append(path)
        target = (s.get("targetType") or {}).get("workoutTargetTypeKey")
        if (ctx.is_swim and target in ("power.zone", "cadence")) or \
                (ctx.sport == "strength_training" and target in ("pace.zone", "speed.zone", "power.zone", "cadence")):
            unmeasurable.append(f"{path} ({target})")
        if ctx.is_swim and (s.get("equipmentType") or {}).get("equipmentTypeKey") == "kickboard" \
                and (s.get("endCondition") or {}).get("conditionTypeKey") == "distance":
            warns.append(f"step {path}: kickboard kick on a distance step may never auto-end (no strokes = "
                         "no lengths); prefer lap_button")
    if no_weight:
        warns.append(f"step{'s' if len(no_weight) > 1 else ''} {', '.join(no_weight)}: no weight set; the watch "
                     "may prefill the previous exercise's weight (use bodyweight: true for 0)")
    if sentinel:
        warns.append(f"step{'s' if len(sentinel) > 1 else ''} {', '.join(sentinel)}: weight -1 lb is the old "
                     "editor's bodyweight marker and makes the watch ask for a weight; set bodyweight: true")
    if unmeasurable:
        warns.append(f"step target{'s' if len(unmeasurable) > 1 else ''} {', '.join(unmeasurable)}: the watch "
                     f"cannot measure this during a {ctx.sport.replace('_', ' ')} workout, so the alert never "
                     "works; put it in the step text instead")
    if long_text:
        warns.append(f"{len(long_text)} step description(s) exceed ~{WATCH_TEXT_LIMIT} characters (steps "
                     f"{', '.join(long_text)}); depending on the watch the rest may sit on a second screen "
                     "- put the target first")
    return warns
