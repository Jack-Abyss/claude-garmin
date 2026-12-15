"""Build Garmin workout JSON from the compact step spec.

Pure (network-free) helpers for building, editing and inspecting Garmin
Connect workouts.

Garmin's workout JSON is verbose and has several undocumented rules that
make hand-written payloads fail or get silently mangled. This module hides
them behind a compact step spec so the MCP tools in ``tools_*.py``
(and any script) can create and edit workouts safely.

Rules encoded here (all learned on a live account):

* ``stepOrder`` must be numbered depth-first across the whole tree
  (repeat groups AND their children), with every ``stepId`` cleared.
  Numbering only the top level makes Garmin silently drop a child from
  each repeat group.
* Each repeat group and its direct children share a ``childStepId`` equal
  to the group's index (1, 2, ...); top-level steps carry ``None``.
* Repeat groups need BOTH ``numberOfIterations`` and ``endConditionValue``.
* Swim distances are stored in the pool's unit (yards for a yard pool)
  with ``preferredEndConditionUnit`` set; never convert them to meters.
* Swim rests use the ``fixed.rest`` end condition; other sports use ``time``.
* Strength steps need a valid ``category`` + ``exerciseName`` pair. A name
  from another category is accepted by the API but stored as ``''``.
* Strength ``weightValue`` is in the step's ``weightUnit`` (pound/kilogram);
  negative values work on workout steps (assisted machines). A bodyweight
  step should carry ``0.0`` - ``None`` lets the watch carry the previous
  exercise's weight forward.
* Creating a workout from a cloned payload fails with HTTP 400 ("Estimated
  distance and/or time values are not consistent with estimatedType")
  unless the server-computed estimate fields are dropped.
* Watches skip the last rest step of every repeat group, so a rest that
  matters after a group belongs outside it (inspect_workout warns).
"""
from __future__ import annotations

from typing import Any, Iterable

from .catalog import keeps_generic_name
from .check import validate_workout
from .spec import (
    EQUIPMENT_ALIASES,
    EQUIPMENT_TYPES,
    METERS_PER,
    NO_EQUIPMENT,
    NO_STROKE,
    STEP_SPEC_KEYS,
    STEP_TYPE_ALIASES,
    STEP_TYPES,
    STROKE_ALIASES,
    STROKE_TYPES,
    SWIM_INSTRUCTIONS,
    UNITS,
    BuildContext,
    SpecError,
    norm_key,
    norm_sport,
    norm_unit,
    number,
    pace_to_mps,
    parse_seconds,
    type_dict,
    whole,
)
from .tree import number_steps

# ---------------------------------------------------------------------------
# Building steps from the compact spec
# ---------------------------------------------------------------------------

def _blank_step(step_type: str) -> dict[str, Any]:
    return {
        "type": "ExecutableStepDTO",
        "stepId": None,
        "stepOrder": None,
        "stepType": type_dict("step", step_type),
        "childStepId": None,
        "description": None,
        "endCondition": type_dict("condition", "lap.button"),
        "endConditionValue": None,
        "preferredEndConditionUnit": None,
        "endConditionCompare": None,
        "targetType": type_dict("target", "no.target"),
        "targetValueOne": None,
        "targetValueTwo": None,
        "targetValueUnit": None,
        "zoneNumber": None,
        "secondaryTargetType": None,
        "secondaryTargetValueOne": None,
        "secondaryTargetValueTwo": None,
        "secondaryTargetValueUnit": None,
        "secondaryZoneNumber": None,
        "endConditionZone": None,
        "strokeType": dict(NO_STROKE),
        "equipmentType": dict(NO_EQUIPMENT),
        "category": None,
        "exerciseName": None,
        "workoutProvider": None,
        "providerExerciseSourceId": None,
        "weightValue": None,
        "weightUnit": None,
    }


def repeat_dto(iterations: Any, children: list[dict[str, Any]], skip_last_rest: bool | None = None) -> dict[str, Any]:
    iterations = whole(iterations, "repeat")
    return {
        "type": "RepeatGroupDTO",
        "stepId": None,
        "stepOrder": None,
        "stepType": type_dict("step", "repeat"),
        "childStepId": None,
        "numberOfIterations": int(iterations),
        "endConditionValue": float(iterations),
        "endCondition": type_dict("condition", "iterations"),
        "preferredEndConditionUnit": None,
        "endConditionCompare": None,
        "skipLastRestStep": None if skip_last_rest is None else bool(skip_last_rest),
        "smartRepeat": False,
        "workoutSteps": children,
    }


def resolve_exercise(value: Any, catalog: dict[str, set[str]] | None) -> tuple[str, str | None]:
    """'PULL_UP/BAND_ASSISTED_PULL_UP', 'BAND_ASSISTED_PULL_UP', {'category','name'} or 'WARM_UP/' .

    A name equal to its category that only Garmin's web catalog lists (CORE/CORE,
    LEG_RAISE/LEG_RAISE, ...) resolves to the bare category: Garmin stores those
    names blank, so asking for them would never read back the same.
    """
    if isinstance(value, dict):
        category = value.get("category")
        name = value.get("name")
        for label, v in (("category", category), ("name", name)):
            if v is not None and not isinstance(v, str):
                raise SpecError(f"exercise {label} must be text, got {v!r}")
    elif not isinstance(value, str):
        raise SpecError(f"exercise must be text like 'CATEGORY/NAME', got {value!r}")
    else:
        text = value.strip().upper().replace(" ", "_").replace("-", "_")
        if "/" in text:
            category, name = text.split("/", 1)
        else:
            category, name = None, text
    category = category.upper() if category else None
    name = name.upper() if name else None
    if catalog is None:
        if not category:
            raise SpecError(f"exercise {value!r}: give CATEGORY/NAME (exercise catalog unavailable)")
        return category, name
    if not category:
        if name in catalog:  # bare category, no specific exercise
            return name, None
        owners = sorted(c for c, names in catalog.items() if name in names)
        if not owners:
            raise SpecError(f"exercise {name!r} not found; search with find_exercise")
        if len(owners) > 1:
            raise SpecError(f"exercise {name!r} exists in several categories {owners}; use CATEGORY/NAME")
        category = owners[0]
    if category not in catalog:
        raise SpecError(f"unknown exercise category {category!r}; search with find_exercise")
    if name and name == category and not keeps_generic_name(category):
        return category, None  # Garmin stores this generic name blank: use the bare category
    if name and name not in catalog[category]:
        raise SpecError(
            f"{name!r} is not in category {category!r} (Garmin would silently store a blank name); "
            "search with find_exercise")
    return category, name


def exercise_for(value: Any, ctx: BuildContext) -> tuple[str, str | None]:
    """resolve_exercise, noting when a generic name becomes the bare category."""
    category, name = resolve_exercise(value, ctx.catalog)
    asked = value.get("name") if isinstance(value, dict) else \
        (str(value).split("/", 1)[1] if "/" in str(value) else None)
    if name is None and asked and str(asked).strip().upper() == category:
        ctx.warnings.append(f"{category}/{category} is stored by Garmin as the bare category {category}; "
                            "used that (name the exercise in the step text, or pick a specific one with "
                            "find_exercise)")
    return category, name


def apply_target(step: dict[str, Any], target: Any, ctx: BuildContext) -> None:
    """Set the step's target from a spec like {'hr': [130, 145]}."""
    for field in ("targetValueOne", "targetValueTwo", "targetValueUnit", "zoneNumber"):
        step[field] = None
    if target in (None, {}, "none", "no.target"):
        step["targetType"] = type_dict("target", "no.target")
        return
    if not isinstance(target, dict) or len(target) not in (1, 2):
        raise SpecError(f"target must be like {{'hr': [130, 145]}}, got {target!r}")
    kind = next((k for k in target if k != "per"), None)
    if kind is None:
        raise SpecError(f"target {target!r} names no target type (hr, power, pace, cadence...)")
    val = target[kind]

    def pair(v: Any, low: float, high: float, unit: str) -> tuple[float, float]:
        if not isinstance(v, (list, tuple)) or len(v) != 2:
            raise SpecError(f"target {kind!r} needs [low, high], got {v!r}")
        lo, hi = sorted((number(v[0], f"{kind} target"), number(v[1], f"{kind} target")))
        if lo < low or hi > high or hi <= 0:
            raise SpecError(f"{kind} target {v!r} is outside {fmt(low)}-{fmt(high)}{unit}")
        return lo, hi

    def fmt(x: float) -> str:
        return str(int(x)) if x == int(x) else str(x)

    def zone(v: Any, top: int) -> int:
        z = whole(v, f"{kind}", 1)
        if z > top:
            raise SpecError(f"{kind} must be 1-{top}, got {v!r}")
        return z

    if kind in ("hr", "heart_rate", "bpm"):
        lo, hi = pair(val, 1, 250, " bpm")
        step["targetType"] = type_dict("target", "heart.rate.zone")
        step["targetValueOne"], step["targetValueTwo"] = lo, hi
    elif kind in ("hr_zone", "heart_rate_zone"):
        step["targetType"] = type_dict("target", "heart.rate.zone")
        step["zoneNumber"] = zone(val, 5)
    elif kind in ("power", "watts"):
        lo, hi = pair(val, 0, 3000, " W")
        step["targetType"] = type_dict("target", "power.zone")
        step["targetValueOne"], step["targetValueTwo"] = lo, hi
    elif kind == "power_zone":
        step["targetType"] = type_dict("target", "power.zone")
        step["zoneNumber"] = zone(val, 7)
    elif kind in ("cadence", "rpm", "spm"):
        lo, hi = pair(val, 0, 300, " rpm")
        step["targetType"] = type_dict("target", "cadence")
        step["targetValueOne"], step["targetValueTwo"] = lo, hi
    elif kind == "pace":
        per = target.get("per") or (("100yd" if ctx.pool_unit == "yard" else "100m") if ctx.is_swim else "km")
        if not isinstance(val, (list, tuple)) or len(val) != 2:
            raise SpecError("pace target needs ['slow', 'fast'] like ['5:30', '5:00']")
        speeds = sorted(pace_to_mps(p, per) for p in val)
        step["targetType"] = type_dict("target", "pace.zone")
        step["targetValueOne"], step["targetValueTwo"] = speeds[0], speeds[1]
        if ctx.is_swim:
            ctx.warnings.append(
                "swim pace targets: Garmin drops the display unit, so some watches show the alert "
                "pace in min/mi; consider putting the pace in the description instead")
    elif kind in ("swim_intensity", "intensity"):
        if not isinstance(val, str):
            raise SpecError(f"swim intensity must be one of {sorted(SWIM_INSTRUCTIONS)}")
        key = norm_key(val)
        if key not in SWIM_INSTRUCTIONS:
            raise SpecError(f"swim intensity must be one of {sorted(SWIM_INSTRUCTIONS)}")
        step["targetType"] = type_dict("target", "swim.instruction")
        step["targetValueOne"] = float(SWIM_INSTRUCTIONS[key])
    else:
        raise SpecError(
            f"unknown target {kind!r}; use hr, hr_zone, power, power_zone, cadence, pace, swim_intensity")


def set_end_condition(step: dict[str, Any], spec: dict[str, Any], ctx: BuildContext) -> None:
    present = [k for k in ("distance", "time", "reps", "lap_button", "calories")
               if spec.get(k) is not None and spec.get(k) is not False]
    if len(present) > 1:
        raise SpecError(f"a step can end on only one of distance/time/reps/lap_button/calories (got {present})")
    if not present:
        return
    kind = present[0]
    step["preferredEndConditionUnit"] = None
    step["endConditionCompare"] = None
    if kind == "lap_button":
        step["endCondition"] = type_dict("condition", "lap.button")
        step["endConditionValue"] = None
    elif kind == "time":
        secs = parse_seconds(spec["time"])
        if secs <= 0:
            raise SpecError("time must be > 0")
        step["endCondition"] = type_dict("condition", "time")
        step["endConditionValue"] = secs
    elif kind == "reps":
        reps = whole(spec["reps"], "reps")
        step["endCondition"] = type_dict("condition", "reps")
        step["endConditionValue"] = float(reps)
        step["endConditionCompare"] = ""
    elif kind == "calories":
        cal = number(spec["calories"], "calories")
        if not 0 < cal <= 100_000:
            raise SpecError("calories must be > 0")
        step["endCondition"] = type_dict("condition", "calories")
        step["endConditionValue"] = cal
    elif kind == "distance":
        value = number(spec["distance"], "distance")
        if not 0 < value <= 1_000_000:
            raise SpecError(f"distance must be > 0, got {spec['distance']!r}")
        step["endCondition"] = type_dict("condition", "distance")
        if ctx.is_swim:
            unit = norm_unit(spec.get("distance_unit") or ctx.pool_unit or "meter")
            if ctx.pool_unit and unit != ctx.pool_unit:
                value = value * METERS_PER[unit] / METERS_PER[ctx.pool_unit]
                unit = ctx.pool_unit
            step["endConditionValue"] = value
            step["preferredEndConditionUnit"] = dict(UNITS[unit])
        else:
            unit = norm_unit(spec.get("distance_unit") or "meter")
            step["endConditionValue"] = value * METERS_PER[unit]
            step["preferredEndConditionUnit"] = dict(UNITS[unit])


def _weight(value: Any, what: str) -> float:
    w = number(value, what)
    if abs(w) > 2000:
        raise SpecError(f"{what} {value!r} is not a plausible weight")
    return w


def set_weight(step: dict[str, Any], spec: dict[str, Any], ctx: BuildContext) -> None:
    if spec.get("bodyweight"):
        step["weightValue"] = 0.0
        step["weightUnit"] = dict(UNITS[ctx.weight_unit])
    elif spec.get("weight_lb") is not None:
        step["weightValue"] = _weight(spec["weight_lb"], "weight_lb")
        step["weightUnit"] = dict(UNITS["pound"])
    elif spec.get("weight_kg") is not None:
        step["weightValue"] = _weight(spec["weight_kg"], "weight_kg")
        step["weightUnit"] = dict(UNITS["kilogram"])


def editor_defaults(step: dict[str, Any], ctx: BuildContext) -> dict[str, Any]:
    """Match what Garmin Connect's own editor stores, so built steps equal hand-made ones."""
    if step.get("type") == "RepeatGroupDTO":
        return step
    if ctx.is_strength:
        step["endConditionCompare"] = ""
        if step.get("category") and step.get("exerciseName") is None:
            step["exerciseName"] = ""
    if ctx.is_swim and (step.get("stepType") or {}).get("stepTypeKey") != "rest" \
            and (step.get("endCondition") or {}).get("conditionTypeKey") == "lap.button" and ctx.pool_unit:
        step["preferredEndConditionUnit"] = dict(UNITS[ctx.pool_unit])
    return step


def check_keys(spec: dict[str, Any]) -> None:
    unknown = set(spec) - STEP_SPEC_KEYS
    if unknown:
        raise SpecError(f"unknown step keys {sorted(unknown)}; allowed: {sorted(STEP_SPEC_KEYS)}")


def check_description(value: Any) -> None:
    if value is not None and not isinstance(value, str):
        raise SpecError(f"description must be text, got {value!r}"[:200])


def weight_unit_key(value: Any) -> str:
    key = norm_key(value)
    if key in ("kg", "kgs", "kilogram", "kilograms"):
        return "kilogram"
    if key in ("lb", "lbs", "pound", "pounds"):
        return "pound"
    raise SpecError(f"weight_unit must be lb or kg, got {value!r}")


def rest_seconds(value: Any) -> float:
    secs = parse_seconds(value)
    if secs <= 0:
        raise SpecError(f"rest must be > 0 seconds (or 'lap'), got {value!r}")
    return secs


REST_SHORTHAND_KEYS = {"rest", "description", "weight_unit", "type"}


def build_step(spec: Any, ctx: BuildContext, path: str = "") -> dict[str, Any]:
    """Turn one compact step spec into a Garmin step DTO (or repeat group)."""
    try:
        return _build_step(spec, ctx, path)
    except SpecError as e:
        if path and not str(e).startswith("step "):
            raise SpecError(f"step {path}: {e}") from None
        raise
    except (ValueError, TypeError, OverflowError, AttributeError) as e:
        raise SpecError(f"step {path or '?'}: invalid value ({e})"[:300]) from None


def _build_step(spec: Any, ctx: BuildContext, path: str) -> dict[str, Any]:
    if not isinstance(spec, dict):
        raise SpecError(f"each step must be an object, got {spec!r}"[:200])
    check_keys(spec)
    check_description(spec.get("description"))

    if "repeat" in spec:
        children = spec.get("steps")
        if not isinstance(children, list) or not children:
            raise SpecError("a repeat needs a non-empty 'steps' list")
        prefix = f"{path}." if path else ""
        return repeat_dto(spec["repeat"], [build_step(c, ctx, f"{prefix}{i}") for i, c in enumerate(children, 1)],
                          spec.get("skip_last_rest"))

    # 'rest' shorthand: {"rest": 30} or {"rest": "lap"}
    if "rest" in spec:
        extra = set(spec) - REST_SHORTHAND_KEYS
        if extra or ("type" in spec and norm_key(spec["type"]) != "rest"):
            raise SpecError(f"'rest' shorthand takes only a duration (or 'lap') and a description; for "
                            f"{sorted(extra) or ['type']} write {{'type': 'rest', 'time': ...}} instead")
        rest = spec["rest"]
        step = _blank_step("rest")
        if rest is True or rest in ("lap", "lap_button"):
            step["endCondition"] = type_dict("condition", "lap.button")
        else:
            step["endCondition"] = type_dict("condition", "fixed.rest" if ctx.is_swim else "time")
            step["endConditionValue"] = rest_seconds(rest)
        step["description"] = spec.get("description")
        if ctx.is_strength or spec.get("weight_unit"):
            # Garmin's editor stamps the workout's weight unit on every strength step, rests included.
            step["weightUnit"] = dict(UNITS[weight_unit_key(spec.get("weight_unit") or ctx.weight_unit)])
        return editor_defaults(step, ctx)

    raw_type = norm_key(spec.get("type") or ("interval"))
    step_type = STEP_TYPE_ALIASES.get(raw_type, raw_type)
    if step_type not in STEP_TYPES or step_type == "repeat":
        raise SpecError(f"unknown step type {spec.get('type')!r}; use {sorted(k for k in STEP_TYPES if k != 'repeat')}")
    step = _blank_step(step_type)
    step["description"] = spec.get("description")
    set_end_condition(step, spec, ctx)
    if step_type == "rest" and step["endCondition"]["conditionTypeKey"] == "time" and ctx.is_swim:
        step["endCondition"] = type_dict("condition", "fixed.rest")

    if ctx.is_swim and step_type == "rest" and (spec.get("stroke") or spec.get("equipment")):
        raise SpecError("stroke/equipment don't apply to swim rest steps")
    if ctx.is_swim and step_type != "rest":
        stroke = spec.get("stroke", "free" if step["endCondition"]["conditionTypeKey"] == "distance" else None)
        if stroke:
            key = STROKE_ALIASES.get(norm_key(stroke), norm_key(stroke))
            if key not in STROKE_TYPES:
                raise SpecError(f"unknown stroke {stroke!r}; use {sorted(STROKE_TYPES)}")
            step["strokeType"] = type_dict("stroke", key)
        if spec.get("equipment"):
            key = EQUIPMENT_ALIASES.get(norm_key(spec["equipment"]), norm_key(spec["equipment"]))
            if key not in EQUIPMENT_TYPES:
                raise SpecError(f"unknown equipment {spec['equipment']!r}; use {sorted(EQUIPMENT_TYPES)}")
            step["equipmentType"] = type_dict("equipment", key)
    elif not ctx.is_swim and (spec.get("stroke") or spec.get("equipment")):
        raise SpecError("stroke/equipment only apply to swim workouts")

    if spec.get("exercise") is not None:
        category, name = exercise_for(spec["exercise"], ctx)
        step["category"] = category
        step["exerciseName"] = name
    set_weight(step, spec, ctx)
    if spec.get("swim_intensity"):
        apply_target(step, {"swim_intensity": spec["swim_intensity"]}, ctx)
    if spec.get("target") is not None:
        apply_target(step, spec["target"], ctx)
    if spec.get("secondary_target") is not None:
        apply_secondary_target(step, spec["secondary_target"], ctx)
    if spec.get("weight_unit") and step.get("weightUnit") is None:
        step["weightUnit"] = dict(UNITS[weight_unit_key(spec["weight_unit"])])
    elif step_type == "rest" and ctx.is_strength and step.get("weightUnit") is None:
        # same as the rest shorthand: the editor stamps the workout's unit on strength rests
        step["weightUnit"] = dict(UNITS[ctx.weight_unit])
    return editor_defaults(step, ctx)


def apply_secondary_target(step: dict[str, Any], target: Any, ctx: BuildContext) -> None:
    """Secondary target (Garmin's swim templates use one for a swim intensity cue)."""
    tmp = _blank_step("interval")
    apply_target(tmp, target, ctx)
    no_target = tmp["targetType"]["workoutTargetTypeKey"] == "no.target"
    step["secondaryTargetType"] = None if no_target else tmp["targetType"]
    step["secondaryTargetValueOne"] = tmp["targetValueOne"]
    step["secondaryTargetValueTwo"] = tmp["targetValueTwo"]
    step["secondaryTargetValueUnit"] = tmp["targetValueUnit"]
    step["secondaryZoneNumber"] = tmp["zoneNumber"]
    if not no_target and step["secondaryTargetValueTwo"] is None and \
            tmp["targetType"]["workoutTargetTypeKey"] == "swim.instruction":
        step["secondaryTargetValueTwo"] = 0.0  # what Garmin's own editor stores


def build_steps(specs: Iterable[Any], ctx: BuildContext) -> list[dict[str, Any]]:
    if not isinstance(specs, list) or not specs:
        raise SpecError("steps must be a non-empty list")
    steps = [build_step(s, ctx, str(i)) for i, s in enumerate(specs, 1)]
    number_steps(steps)
    return steps


def build_workout(name: str, sport: str, steps: list[Any], description: str | None = None,
                  pool_length: float | None = None, pool_unit: str | None = None,
                  catalog: dict[str, set[str]] | None = None,
                  weight_unit: str = "pound") -> tuple[dict[str, Any], list[str]]:
    """Return (workout payload ready for upload, warnings).

    weight_unit ("pound" or "kilogram") is stamped on bodyweight and rest steps
    of strength workouts; explicit weight_lb / weight_kg always win.
    """
    sport_key = norm_sport(sport)
    unit = None
    if sport_key == "swimming":
        unit = norm_unit(pool_unit or "meter")
        if unit not in ("yard", "meter"):
            raise SpecError("pool_unit must be yd or m")
        pool_length = float(pool_length or 25.0)
    check_description(description)
    if pool_length is not None:
        pool_length = number(pool_length, "pool_length")
        if not 0 < pool_length <= 1000:
            raise SpecError(f"pool_length must be > 0, got {pool_length!r}")
    ctx = BuildContext(sport_key, unit, catalog, weight_unit_key(weight_unit or "pound"))
    built = build_steps(steps, ctx)
    workout: dict[str, Any] = {
        "workoutName": name,
        "description": description,
        "sportType": type_dict("sport", sport_key),
        "subSportType": None,
        "workoutSegments": [{
            "segmentOrder": 1,
            "sportType": type_dict("sport", sport_key),
            "workoutSteps": built,
        }],
    }
    if sport_key == "swimming":
        workout["poolLength"] = pool_length
        workout["poolLengthUnit"] = dict(UNITS[unit])
    return workout, ctx.warnings + validate_workout(workout, catalog)


