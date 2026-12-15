"""Export Garmin workouts to the step spec, and diff two workouts field by field."""
from __future__ import annotations

from typing import Any

from .check import is_bodyweight_sentinel
from .spec import (
    METERS_PER,
    PACE_PER_METERS,
    SWIM_INSTRUCTIONS,
    SpecError,
    fmt_pace,
    swim_pace_per,
    workout_weight_unit,
)
from .tree import iter_steps, segment_steps

# ---------------------------------------------------------------------------
# Export (Garmin JSON -> compact spec) and structural diff
# ---------------------------------------------------------------------------

def _target_to_spec(key: str | None, lo: Any, hi: Any, zone: Any,
                    pace_per: str = "km") -> dict[str, Any] | None:
    if not key or key == "no.target":
        return None
    if key in ("heart.rate.zone", "power.zone", "cadence"):
        if key != "cadence" and zone is not None and zone >= 1:
            return {"hr_zone" if key == "heart.rate.zone" else "power_zone": int(zone)}
        if lo is None or hi is None:
            return None  # an empty or zone-0 target: Garmin treats it as no target
        return {{"heart.rate.zone": "hr", "power.zone": "power"}.get(key, "cadence"): [lo, hi]}
    if key in ("pace.zone", "speed.zone") and lo and hi:
        m = PACE_PER_METERS[pace_per]
        return {"pace": [fmt_pace(m / lo), fmt_pace(m / hi)], "per": pace_per}
    if key == "swim.instruction" and lo:
        names = {v: k for k, v in SWIM_INSTRUCTIONS.items()}
        return {"swim_intensity": names.get(int(lo), "moderate")}
    raise SpecError(f"target type {key!r} cannot be exported to the step spec")


def step_to_spec(step: dict[str, Any], sport: str, pool_unit: str | None = None,
                 weight_unit: str = "pound") -> dict[str, Any]:
    """Inverse of build_step for the fields the spec covers.

    weight_unit is the workout's unit: steps in another unit, and every
    kilogram step, name their unit so a rebuild under any default matches.
    """
    if step.get("type") == "RepeatGroupDTO":
        out: dict[str, Any] = {"repeat": int(step.get("numberOfIterations") or step.get("endConditionValue") or 1),
                               "steps": [step_to_spec(c, sport, pool_unit, weight_unit)
                                         for c in step.get("workoutSteps") or []]}
        if step.get("skipLastRestStep") is not None:
            out["skip_last_rest"] = step.get("skipLastRestStep")
        return out
    stype = (step.get("stepType") or {}).get("stepTypeKey")
    cond = (step.get("endCondition") or {}).get("conditionTypeKey")
    val = step.get("endConditionValue")
    out = {}
    is_swim = sport == "swimming"
    wu = (step.get("weightUnit") or {}).get("unitKey")
    simple_rest = stype == "rest" and cond in ("lap.button", "time", "fixed.rest") and not step.get("category") \
        and (step.get("targetType") or {}).get("workoutTargetTypeKey") in (None, "no.target") \
        and (step.get("secondaryTargetType") or {}).get("workoutTargetTypeKey") in (None, "no.target") \
        and step.get("weightValue") is None \
        and not (step.get("strokeType") or {}).get("strokeTypeKey") \
        and not (step.get("equipmentType") or {}).get("equipmentTypeKey")
    if simple_rest:
        out["rest"] = "lap" if cond == "lap.button" else (int(val) if float(val or 0).is_integer() else val)
        if wu and (wu == "kilogram" or wu != weight_unit):
            out["weight_unit"] = "kg" if wu == "kilogram" else "lb"
    else:
        out["type"] = stype
        if cond == "lap.button":
            out["lap_button"] = True
        elif cond in ("time", "fixed.rest"):
            out["time"] = int(val) if float(val or 0).is_integer() else val
        elif cond == "reps":
            out["reps"] = int(val or 0)
        elif cond == "calories":
            out["calories"] = val
        elif cond == "distance":
            unit = (step.get("preferredEndConditionUnit") or {}).get("unitKey")
            if is_swim:
                out["distance"] = int(val) if float(val or 0).is_integer() else val
            elif unit in ("kilometer", "mile", "yard"):
                out["distance"] = round(float(val) / METERS_PER[unit], 6)
                out["distance_unit"] = {"kilometer": "km", "mile": "mi", "yard": "yd"}[unit]
            else:
                out["distance"] = val
        else:
            raise SpecError(f"end condition {cond!r} cannot be exported to the step spec")
    if step.get("description"):
        out["description"] = step["description"]
    if not simple_rest:
        if step.get("category"):
            out["exercise"] = f"{step['category']}/{step['exerciseName']}" if step.get("exerciseName") else step["category"]
        w = step.get("weightValue")
        if is_bodyweight_sentinel(step):
            out["bodyweight"] = True  # the old editor's -1 lb marker means bodyweight
        elif w is not None:
            out["weight_kg" if wu == "kilogram" else "weight_lb"] = round(float(w), 2)
        elif wu and (wu == "kilogram" or wu != weight_unit or stype != "rest"):
            out["weight_unit"] = "kg" if wu == "kilogram" else "lb"
        if is_swim:
            stroke = (step.get("strokeType") or {}).get("strokeTypeKey")
            if stroke or cond == "distance":
                out["stroke"] = stroke
            equip = (step.get("equipmentType") or {}).get("equipmentTypeKey")
            if equip:
                out["equipment"] = equip
        per = swim_pace_per(pool_unit) if is_swim else "km"
        t = _target_to_spec((step.get("targetType") or {}).get("workoutTargetTypeKey"),
                            step.get("targetValueOne"), step.get("targetValueTwo"), step.get("zoneNumber"), per)
        if t:
            out["target"] = t
        sec = _target_to_spec((step.get("secondaryTargetType") or {}).get("workoutTargetTypeKey"),
                              step.get("secondaryTargetValueOne"), step.get("secondaryTargetValueTwo"),
                              step.get("secondaryZoneNumber"), per)
        if sec:
            out["secondary_target"] = sec
    return out


def workout_to_spec(workout: dict[str, Any]) -> dict[str, Any]:
    """Export a Garmin workout as the compact spec create_workout accepts."""
    sport = (workout.get("sportType") or {}).get("sportTypeKey") or "other"
    pool_unit = (workout.get("poolLengthUnit") or {}).get("unitKey") if sport == "swimming" else None
    weight_unit = workout_weight_unit(workout)
    spec: dict[str, Any] = {"name": workout.get("workoutName"), "sport": sport,
                            "description": workout.get("description") or "",
                            "steps": [step_to_spec(s, sport, pool_unit, weight_unit)
                                      for s in segment_steps(workout)]}
    if sport == "swimming":
        spec["pool_length"] = float(workout.get("poolLength") or 25)
        spec["pool_unit"] = "yd" if pool_unit == "yard" else "m"
    if any((s.get("weightUnit") or {}).get("unitKey") for _, s, _, _ in iter_steps(segment_steps(workout))):
        spec["weight_unit"] = "kg" if weight_unit == "kilogram" else "lb"
    return spec


def norm_step(s: dict[str, Any]) -> dict[str, Any]:
    if s.get("type") == "RepeatGroupDTO":
        return {"kind": "repeat", "iterations": int(s.get("numberOfIterations") or 0),
                "skip_last_rest": s.get("skipLastRestStep"), "children": len(s.get("workoutSteps") or [])}
    cond = (s.get("endCondition") or {}).get("conditionTypeKey")
    val = s.get("endConditionValue")
    w = s.get("weightValue")

    def key(d: Any, k: str) -> Any:
        return (d or {}).get(k)

    def num(v: Any) -> Any:
        return None if v is None else round(float(v), 2)

    return {
        "kind": "step",
        "type": key(s.get("stepType"), "stepTypeKey"),
        "end": cond,
        "value": num(val) if cond != "lap.button" else None,
        "unit": key(s.get("preferredEndConditionUnit"), "unitKey") if cond == "distance" else None,
        "target": key(s.get("targetType"), "workoutTargetTypeKey") or "no.target",
        "target_values": (num(s.get("targetValueOne")), num(s.get("targetValueTwo")), s.get("zoneNumber")),
        "secondary": key(s.get("secondaryTargetType"), "workoutTargetTypeKey"),
        "secondary_values": (num(s.get("secondaryTargetValueOne")), num(s.get("secondaryTargetValueTwo"))),
        "stroke": key(s.get("strokeType"), "strokeTypeKey"),
        "equipment": key(s.get("equipmentType"), "equipmentTypeKey"),
        "exercise": (s.get("category") or None, s.get("exerciseName") or None),
        "weight": None if w is None else round(float(w), 1),
        "weight_unit": key(s.get("weightUnit"), "unitKey"),
        "description": s.get("description") or None,
    }


def diff_workouts(a: dict[str, Any], b: dict[str, Any], compare_names: bool = False) -> list[str]:
    """Every structural difference between two workouts (step by step, field by field)."""
    out: list[str] = []
    top = [("sport", lambda w: (w.get("sportType") or {}).get("sportTypeKey")),
           ("description", lambda w: w.get("description") or None),
           ("pool", lambda w: (round(float(w.get("poolLength")), 2) if w.get("poolLength") else None,
                               (w.get("poolLengthUnit") or {}).get("unitKey")))]
    if compare_names:
        top.insert(0, ("name", lambda w: w.get("workoutName")))
    for label, f in top:
        if f(a) != f(b):
            out.append(f"workout {label}: {f(a)!r} != {f(b)!r}")
    sa = list(iter_steps(segment_steps(a)))
    sb = list(iter_steps(segment_steps(b)))
    pa = [p for p, *_ in sa]
    pb = [p for p, *_ in sb]
    if pa != pb:
        out.append(f"step tree differs: {len(sa)} vs {len(sb)} steps; first mismatch at "
                   f"{next((x for x, y in zip(pa, pb) if x != y), 'end')}")
    for (p, x, _, _), (_, y, _, _) in zip(sa, sb):
        nx, ny = norm_step(x), norm_step(y)
        for k in nx:
            if nx[k] != ny.get(k):
                out.append(f"step {p} {k}: {nx[k]!r} != {ny.get(k)!r}")
    return out



def verify_readback(sent: dict[str, Any], got: dict[str, Any]) -> list[str]:
    """Compare what we sent with what Garmin stored; return every difference."""
    return diff_workouts(sent, got, compare_names=True)
