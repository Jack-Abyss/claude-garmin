"""In-place edit operations on Garmin workout JSON, addressed by step path or match."""
from __future__ import annotations

import copy
import re
from typing import Any

from .build import (
    apply_secondary_target,
    apply_target,
    build_step,
    check_description,
    check_keys,
    editor_defaults,
    exercise_for,
    repeat_dto,
    rest_seconds,
    set_end_condition,
    set_weight,
)
from .check import describe_step, validate_workout
from .spec import (
    EQUIPMENT_ALIASES,
    EQUIPMENT_TYPES,
    LB_TO_KG,
    METERS_PER,
    NO_EQUIPMENT,
    NO_STROKE,
    SERVER_FIELDS,
    STEP_TYPE_ALIASES,
    STEP_TYPES,
    STROKE_ALIASES,
    STROKE_TYPES,
    UNITS,
    BuildContext,
    SpecError,
    fmt_seconds,
    norm_key,
    norm_unit,
    number,
    type_dict,
    whole,
    workout_context,
)
from .tree import get_by_path, iter_steps, norm_path, number_steps, segment_steps


def _step_matches(step: dict[str, Any], match: dict[str, Any]) -> bool:
    for k, v in match.items():
        if k == "description_contains":
            if str(v).lower() not in (step.get("description") or "").lower():
                return False
        elif k == "exercise":
            want = str(v).upper()
            cat = step.get("category") or ""
            have = f"{cat}/{step.get('exerciseName') or ''}"
            # CAT/CAT is what Garmin stores blank (CAT/''), so it matches the bare category too
            generic = want == f"{cat}/{cat}" and not step.get("exerciseName")
            if not generic and want not in (have, step.get("exerciseName") or "", cat):
                return False
        elif k == "category":
            if (step.get("category") or "").upper() != str(v).upper():
                return False
        elif k == "type":
            want = STEP_TYPE_ALIASES.get(norm_key(v), norm_key(v))
            if (step.get("stepType") or {}).get("stepTypeKey") != want:
                return False
        elif k == "end":
            if (step.get("endCondition") or {}).get("conditionTypeKey") != str(v):
                return False
        elif k == "value":
            if step.get("endConditionValue") is None or abs(float(step["endConditionValue"]) - float(v)) > 1e-6:
                return False
        else:
            raise SpecError(
                f"unknown match key {k!r}; use description_contains, exercise, category, type, end, value")
    return True


def _path_list(paths: Any) -> list[Any]:
    """'paths' as a list; a single string is one path ("12" is step 12, not steps 1 and 2)."""
    if isinstance(paths, (str, int)) and not isinstance(paths, bool):
        return [paths]
    if not isinstance(paths, list):
        raise SpecError(f"'paths' must be a list of step paths like ['3', '3.2'], got {paths!r}"[:200])
    return paths


def select_steps(steps: list[dict[str, Any]], op: dict[str, Any], default_all: bool = False) -> list[tuple[str, dict[str, Any], list[dict[str, Any]], int]]:
    """Resolve an op's 'path' / 'paths' / 'match' (+ 'within') to concrete steps."""
    if op.get("path") is not None or op.get("paths"):
        paths = [op["path"]] if op.get("path") is not None else _path_list(op["paths"])
        found, seen = [], set()
        for p in paths:
            s, parent, i = get_by_path(steps, p)
            if id(s) not in seen:
                seen.add(id(s))
                found.append((norm_path(p), s, parent, i))
        return found
    match = op.get("match")
    if not isinstance(match, dict) or not match:
        raise SpecError("operation needs 'path', 'paths' or a non-empty 'match'")
    within = op.get("within")
    hits = [(p, s, parent, i) for p, s, parent, i in iter_steps(steps)
            if _step_matches(s, match) and (within is None or p.startswith(str(within) + "."))]
    if not hits:
        raise SpecError(f"no step matches {match!r}")
    if len(hits) > 1 and not (op.get("all") or default_all):
        raise SpecError(
            f"{len(hits)} steps match {match!r} (paths {[h[0] for h in hits]}); pass all=true or use a path")
    return hits


# ---------------------------------------------------------------------------
# Editing
# ---------------------------------------------------------------------------

EDIT_OPS = ("rename", "set_description", "update_step", "insert_step", "remove_step",
            "move_step", "set_repeat", "wrap_in_repeat", "unwrap_repeat", "replace_steps",
            "set_pool", "replace_text")

END_KEYS = ("distance", "time", "reps", "lap_button", "calories")


def _update_step(step: dict[str, Any], changes: dict[str, Any], ctx: BuildContext) -> None:
    if not isinstance(changes, dict) or not changes:
        raise SpecError("update_step needs a non-empty 'set' object")
    if step.get("type") == "RepeatGroupDTO":
        allowed = {"repeat", "skip_last_rest"}
        if set(changes) - allowed:
            raise SpecError(f"a repeat group only accepts {sorted(allowed)} in 'set'")
        if "repeat" in changes:
            n = whole(changes["repeat"], "repeat")
            old = step.get("numberOfIterations")
            if old and int(old) != n:
                ctx.repeat_changes.append((step, int(old), n))
            step["numberOfIterations"] = n
            step["endConditionValue"] = float(n)
        if "skip_last_rest" in changes:
            step["skipLastRestStep"] = bool(changes["skip_last_rest"])
        return
    check_keys(changes)
    if {"repeat", "steps"} & set(changes):
        raise SpecError("use wrap_in_repeat to turn a step into a repeat group")
    for k in END_KEYS + ("rest",):
        if k in changes and changes[k] is None:
            raise SpecError(f"'{k}': null is not allowed; give a value (or set a different end condition)")
    if "description" in changes:
        check_description(changes["description"])
    if not ctx.is_swim and (changes.get("stroke") or changes.get("equipment") not in (None, "", "none")):
        raise SpecError("stroke/equipment only apply to swim workouts")
    _warn_stale_text(step, changes, ctx)
    if "type" in changes:
        key = STEP_TYPE_ALIASES.get(norm_key(changes["type"]), norm_key(changes["type"]))
        if key not in STEP_TYPES or key == "repeat":
            raise SpecError(f"unknown step type {changes['type']!r}")
        step["stepType"] = type_dict("step", key)
    if "description" in changes:
        step["description"] = changes["description"]
    if "rest" in changes:
        rest = changes["rest"]
        if "type" not in changes:
            step["stepType"] = type_dict("step", "rest")  # {"rest": N} makes it a rest step
        if rest is True or rest in ("lap", "lap_button"):
            set_end_condition(step, {"lap_button": True}, ctx)
        else:
            step["endCondition"] = type_dict("condition", "fixed.rest" if ctx.is_swim else "time")
            step["endConditionValue"] = rest_seconds(rest)
            step["preferredEndConditionUnit"] = None
            step["endConditionCompare"] = None
    else:
        end_changes = {k: changes[k] for k in END_KEYS if k in changes}
        if end_changes:
            pref = (step.get("preferredEndConditionUnit") or {}).get("unitKey")
            if "distance_unit" in changes:
                end_changes["distance_unit"] = changes["distance_unit"]
            set_end_condition(step, end_changes, ctx)
            # A bare distance is metres, as in create_workout; keep the step's
            # display unit (km, mi) so the watch shows it the same way.
            if ("distance" in changes and "distance_unit" not in changes and not ctx.is_swim
                    and pref in METERS_PER):
                step["preferredEndConditionUnit"] = dict(UNITS[pref])
    is_rest = (step.get("stepType") or {}).get("stepTypeKey") == "rest"
    if ctx.is_swim and is_rest and (changes.get("stroke") or changes.get("equipment") not in (None, "", "none")):
        raise SpecError("stroke/equipment don't apply to swim rest steps")
    if "stroke" in changes:
        key = STROKE_ALIASES.get(norm_key(changes["stroke"]), norm_key(changes["stroke"]))
        if key not in STROKE_TYPES:
            raise SpecError(f"unknown stroke {changes['stroke']!r}")
        step["strokeType"] = type_dict("stroke", key)
    if "equipment" in changes:
        if changes["equipment"] in (None, "", "none"):
            step["equipmentType"] = dict(NO_EQUIPMENT)
        else:
            key = EQUIPMENT_ALIASES.get(norm_key(changes["equipment"]), norm_key(changes["equipment"]))
            if key not in EQUIPMENT_TYPES:
                raise SpecError(f"unknown equipment {changes['equipment']!r}")
            step["equipmentType"] = type_dict("equipment", key)
    if "exercise" in changes:
        if changes["exercise"] in (None, ""):
            step["category"], step["exerciseName"] = None, None
        else:
            step["category"], step["exerciseName"] = exercise_for(changes["exercise"], ctx)
    if {"weight_lb", "weight_kg", "bodyweight"} & set(changes):
        if not changes.get("bodyweight") and all(changes.get(k) is None for k in ("weight_lb", "weight_kg")):
            step["weightValue"] = None  # {"weight_lb": null} clears the weight
        else:
            set_weight(step, changes, ctx)
    if "swim_intensity" in changes:
        apply_target(step, {"swim_intensity": changes["swim_intensity"]}, ctx)
    if "target" in changes:
        apply_target(step, changes["target"], ctx)
    if "secondary_target" in changes:
        apply_secondary_target(step, changes["secondary_target"], ctx)
    _consistent_end(step, ctx)
    editor_defaults(step, ctx)


def _consistent_end(step: dict[str, Any], ctx: BuildContext) -> None:
    """After a type or end-condition change, keep the step in a shape build_step produces:
    swim rests end on fixed.rest, everything else on time; swim rests carry no stroke,
    equipment or distance unit."""
    is_rest = (step.get("stepType") or {}).get("stepTypeKey") == "rest"
    cond = (step.get("endCondition") or {}).get("conditionTypeKey")
    if ctx.is_swim and is_rest and cond == "time":
        step["endCondition"] = type_dict("condition", "fixed.rest")
    elif cond == "fixed.rest" and not (ctx.is_swim and is_rest):
        step["endCondition"] = type_dict("condition", "time")
    cond = step["endCondition"]["conditionTypeKey"]
    if cond != "distance" and not (ctx.is_swim and not is_rest and cond == "lap.button"):
        step["preferredEndConditionUnit"] = None
    if ctx.is_swim and is_rest:
        step["strokeType"] = dict(NO_STROKE)
        step["equipmentType"] = dict(NO_EQUIPMENT)
    if is_rest and ctx.is_strength and step.get("weightUnit") is None:
        step["weightUnit"] = dict(UNITS[ctx.weight_unit])  # as build_step stamps strength rests


def _descendants(step: dict[str, Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for c in step.get("workoutSteps") or []:
        out.append(c)
        out.extend(_descendants(c))
    return out


def _warn_stale_text(step: dict[str, Any], changes: dict[str, Any], ctx: BuildContext) -> None:
    """Warn when a number changes but the watch text still shows the old one."""
    if "description" in changes:
        return
    desc = (step.get("description") or "").lower()
    if not desc:
        return
    old_val = step.get("endConditionValue")
    cond = (step.get("endCondition") or {}).get("conditionTypeKey")
    stale = []
    if "reps" in changes and cond == "reps" and old_val and whole(changes["reps"], "reps") != int(old_val):
        n = int(old_val)
        if re.search(rf"(x\s*{n}\b|\b{n}\s*reps?)", desc):
            stale.append(f"{n} reps")
    if {"time", "rest"} & set(changes) and cond in ("time", "fixed.rest") and old_val:
        n = int(old_val)
        secs_in_text = [int(x) for x in re.findall(r"\b(\d+)\s*(?:s|sec|secs|seconds)\b", desc)]
        if n in secs_in_text or (n % 60 == 0 and re.search(rf"\b{n // 60}\s*min", desc)):
            stale.append(fmt_seconds(n))
        elif len(secs_in_text) > 1 and sum(secs_in_text) == n:  # "LEFT 30 sec, then RIGHT 30 sec"
            stale.append(" + ".join(f"{x} s" for x in secs_in_text))
    if "distance" in changes and cond == "distance" and old_val and re.search(rf"\b{int(old_val)}\b", desc):
        stale.append(f"{int(old_val)}")
    if {"weight_lb", "weight_kg", "bodyweight"} & set(changes) and step.get("weightValue"):
        # the text may give the weight in either unit ("4 kg DB" on a step stored as 8.8 lb)
        w = abs(float(step["weightValue"]))
        in_kg = (step.get("weightUnit") or {}).get("unitKey") == "kilogram"
        old = {"kg": w if in_kg else w * LB_TO_KG, "lb": w / LB_TO_KG if in_kg else w}
        for num, unit in re.findall(r"(\d+(?:\.\d+)?)\s*(lb|kg)", desc):
            if abs(float(num) - old[unit]) <= 0.6:
                stale.append(f"{num} {unit}")
                break
    if stale:
        ctx.warnings.append(f"step text still says {', '.join(stale)}: \"{step.get('description')}\" - "
                            "update 'description' too so the watch shows the new value")


def _warn_stale_counts(steps: list[dict[str, Any]], ctx: BuildContext) -> None:
    """After a repeat count changes, flag step text that still names the old count
    ("NEXT: 3 rounds of 4 x 100") in the group, its children and its siblings."""
    for group, old, new in ctx.repeat_changes:
        pattern = re.compile(rf"(?<![\d.:])({old}\s*x\b|x\s*{old}\b|{old}\s*(?:rounds?|sets?|times)\b)", re.I)
        nearby: list[tuple[str, dict[str, Any]]] = []
        for path, st, parent, _ in iter_steps(steps):
            if st is group:
                nearby += [(p, x) for p, x, _, _ in iter_steps(parent) if not p.count(".")]
                nearby += [(f"{path}.{p}", x) for p, x, _, _ in iter_steps(group.get("workoutSteps") or [])]
                break
        seen = set()
        for _, st in nearby:
            desc = st.get("description") or ""
            hit = pattern.search(desc) if isinstance(desc, str) else None
            if hit and id(st) not in seen:
                seen.add(id(st))
                ctx.warnings.append(f"repeat changed x{old} -> x{new} but step text still says "
                                    f"\"{hit.group(0)}\": \"{desc}\" - update it too")


def _anchor(steps: list[dict[str, Any]], op: dict[str, Any], key: str) -> tuple[list[dict[str, Any]], int]:
    """Resolve 'after'/'before' (path string, or {'match':..}) to (parent list, index)."""
    ref = op[key]
    if isinstance(ref, dict):
        hits = select_steps(steps, {"match": ref.get("match", ref), "within": ref.get("within")})
        _, _, parent, i = hits[0]
    else:
        _, parent, i = get_by_path(steps, str(ref))
    return parent, (i + 1 if key == "after" else i)


def apply_operations(workout: dict[str, Any], operations: list[dict[str, Any]],
                     catalog: dict[str, set[str]] | None = None) -> tuple[list[str], list[str]]:
    """Apply edit operations to the workout. Returns (change log, warnings).

    All or nothing: the operations run on a copy, and the workout is only
    updated when every one of them succeeds. Paths in each operation refer to
    the workout as it stands when that operation runs (earlier inserts and
    removals shift later paths).
    """
    if not isinstance(operations, list) or not operations:
        raise SpecError("operations must be a non-empty list")
    _apply(copy.deepcopy(workout), copy.deepcopy(operations), catalog)  # raises before touching the original
    return _apply(workout, operations, catalog)  # same, deterministic edits; keeps callers' references valid


def _apply(workout: dict[str, Any], operations: list[dict[str, Any]],
           catalog: dict[str, set[str]] | None) -> tuple[list[str], list[str]]:
    ctx = workout_context(workout, catalog)
    steps = segment_steps(workout)
    log: list[str] = []
    for n, op in enumerate(operations, 1):
        if not isinstance(op, dict) or op.get("op") not in EDIT_OPS:
            raise SpecError(f"operation {n}: 'op' must be one of {list(EDIT_OPS)}")
        kind = op["op"]
        try:
            if kind == "rename":
                old = workout.get("workoutName")
                workout["workoutName"] = str(op["name"])
                log.append(f"renamed {old!r} -> {op['name']!r}")
            elif kind == "set_description":
                check_description(op.get("text"))
                workout["description"] = op.get("text")
                log.append("workout description updated")
            elif kind == "set_pool":
                if ctx.sport != "swimming":
                    raise SpecError("set_pool only applies to swim workouts")
                unit = norm_unit(op.get("unit") or ctx.pool_unit or "meter")
                if unit not in ("yard", "meter"):
                    raise SpecError("pool unit must be yd or m")
                length = number(op["length"], "pool length") if op.get("length") is not None \
                    else float(workout.get("poolLength") or 25)
                if not 0 < length <= 1000:
                    raise SpecError(f"pool length must be > 0, got {op.get('length')!r}")
                old_unit = ctx.pool_unit
                workout["poolLength"] = length
                workout["poolLengthUnit"] = dict(UNITS[unit])
                log.append(f"pool set to {workout['poolLength']:g} {unit}")
                if old_unit and old_unit != unit:
                    # Step distances are stored in the pool's unit; keep the numbers
                    # (a 100 stays a 100) and relabel them.
                    relabelled = 0
                    for _, st, _, _ in iter_steps(steps):
                        if (st.get("preferredEndConditionUnit") or {}).get("unitKey") == old_unit:
                            st["preferredEndConditionUnit"] = dict(UNITS[unit])
                            relabelled += 1
                    if relabelled:
                        log.append(f"{relabelled} step distance(s) now in {unit} (numbers unchanged)")
                ctx = workout_context(workout, catalog)
            elif kind == "update_step":
                hits = select_steps(steps, op)
                for path, s, _, _ in hits:
                    before = describe_step(s, ctx)
                    _update_step(s, op.get("set") or {}, ctx)
                    log.append(f"step {path}: {before} -> {describe_step(s, ctx)}")
            elif kind == "insert_step":
                key = "after" if "after" in op else "before" if "before" in op else None
                specs = op.get("steps") or ([op["step"]] if "step" in op else None)
                if not specs:
                    raise SpecError("insert_step needs 'step' (or 'steps')")
                if key is None:
                    parent, idx = steps, (0 if op.get("at") == "start" else len(steps))
                else:
                    parent, idx = _anchor(steps, op, key)
                if not isinstance(specs, list):
                    raise SpecError("insert_step 'steps' must be a list")
                new = [build_step(s, ctx) for s in specs]
                parent[idx:idx] = new
                where = f"{key} {op[key]}" if key else op.get("at", "end")
                log.append(f"inserted {len(new)} step(s) {where}: " + "; ".join(describe_step(s, ctx) for s in new))
            elif kind == "remove_step":
                hits = select_steps(steps, op)
                # remove deepest/last first so indices stay valid
                for path, s, parent, i in sorted(hits, key=lambda h: [int(x) for x in h[0].split(".")], reverse=True):
                    parent.pop(i)
                    log.append(f"removed step {path}: {describe_step(s, ctx)}")
            elif kind == "move_step":
                (path, s, parent, i), = select_steps(steps, op)
                key = "after" if "after" in op else "before" if "before" in op else None
                if key is None:
                    raise SpecError("move_step needs 'after' or 'before'")
                dest, idx = _anchor(steps, op, key)  # resolved before removing the step
                if dest is s.get("workoutSteps") or any(dest is d.get("workoutSteps") for d in _descendants(s)):
                    raise SpecError("cannot move a repeat group inside itself")
                parent.pop(i)
                if dest is parent and idx > i:
                    idx -= 1
                dest.insert(idx, s)
                log.append(f"moved step {path} {key} {op[key]}")
            elif kind == "set_repeat":
                hits = select_steps(steps, op)
                for path, s, _, _ in hits:
                    if s.get("type") != "RepeatGroupDTO":
                        raise SpecError(f"step {path} is not a repeat group")
                    _update_step(s, {"repeat": op["iterations"]}, ctx)
                    log.append(f"repeat {path} -> x{op['iterations']}")
            elif kind == "wrap_in_repeat":
                paths = _path_list(op.get("paths")) if op.get("paths") else None
                if not paths:
                    raise SpecError("wrap_in_repeat needs 'paths' (consecutive siblings)")
                located = [get_by_path(steps, p) for p in paths]
                parents = {id(pl) for _, pl, _ in located}
                idxs = sorted(i for _, _, i in located)
                if len(parents) != 1 or idxs != list(range(idxs[0], idxs[0] + len(idxs))):
                    raise SpecError("wrap_in_repeat paths must be consecutive steps with the same parent")
                parent = located[0][1]
                block = parent[idxs[0]: idxs[-1] + 1]
                iterations = whole(op["iterations"], "iterations")
                parent[idxs[0]: idxs[-1] + 1] = [repeat_dto(iterations, block)]
                log.append(f"wrapped steps {paths} in a x{op['iterations']} repeat")
            elif kind == "unwrap_repeat":
                (path, s, parent, i), = select_steps(steps, op)
                if s.get("type") != "RepeatGroupDTO":
                    raise SpecError(f"step {path} is not a repeat group")
                parent[i:i + 1] = s.get("workoutSteps") or []
                log.append(f"unwrapped repeat {path}")
            elif kind == "replace_steps":
                if not isinstance(op["steps"], list) or not op["steps"]:
                    raise SpecError("replace_steps needs a non-empty 'steps' list")
                new = [build_step(s, ctx, str(i)) for i, s in enumerate(op["steps"], 1)]
                steps[:] = new
                log.append(f"replaced all steps ({len(new)} top-level)")
            elif kind == "replace_text":
                log.extend(_replace_text(workout, steps, op))
        except SpecError as e:
            raise SpecError(f"operation {n} ({kind}): {e}") from None
        except KeyError as e:
            raise SpecError(f"operation {n} ({kind}): missing field {e}") from None
        except (ValueError, TypeError, OverflowError, AttributeError) as e:
            if kind in ("move_step", "unwrap_repeat") and "unpack" in str(e):
                e = "takes exactly one step (one 'path', or a 'match' that hits one step)"
            raise SpecError(f"operation {n} ({kind}): invalid value ({e})"[:300]) from None
    if not steps:
        raise SpecError("the workout would have no steps left")
    for path, st, _, _ in iter_steps(steps):
        if st.get("type") == "RepeatGroupDTO" and not st.get("workoutSteps"):
            raise SpecError(f"repeat group {path} would be empty; remove it or unwrap it")
    number_steps(steps)
    _warn_stale_counts(steps, ctx)
    return log, list(dict.fromkeys(ctx.warnings + validate_workout(workout, catalog)))


def _replace_text(workout: dict[str, Any], steps: list[dict[str, Any]], op: dict[str, Any]) -> list[str]:
    """{"op": "replace_text", "old": "45 s", "new": "60 s"} in step descriptions
    (all steps, or those picked by path / paths / match), plus the workout
    description with "include_workout": true."""
    old, new = op.get("old"), op.get("new")
    if not isinstance(old, str) or not old:
        raise SpecError("replace_text needs 'old': the text to find")
    if not isinstance(new, str):
        raise SpecError("replace_text needs 'new': the replacement text (\"\" to delete)")
    if op.get("path") is not None or op.get("paths") or op.get("match"):
        targets = [(p, s) for p, s, _, _ in select_steps(steps, op, default_all=True)]
    else:
        within = op.get("within")
        targets = [(p, s) for p, s, _, _ in iter_steps(steps)
                   if within is None or p.startswith(norm_path(within) + ".")]
    log = []
    for path, st in targets:
        desc = st.get("description")
        if isinstance(desc, str) and old in desc:
            st["description"] = desc.replace(old, new)
            log.append(f"step {path}: \"{desc}\" -> \"{st['description']}\"")
    if op.get("include_workout") and isinstance(workout.get("description"), str) \
            and old in workout["description"]:
        workout["description"] = workout["description"].replace(old, new)
        log.append("workout description updated")
    if not log:
        raise SpecError(f"{old!r} not found in the selected step texts")
    return log


def strip_for_create(workout: dict[str, Any]) -> dict[str, Any]:
    """Deep copy with server-owned fields and step ids removed (for clone/create)."""
    w = copy.deepcopy(workout)
    for field in SERVER_FIELDS:
        w.pop(field, None)
    for seg in w.get("workoutSegments") or []:
        for field in ("estimatedDurationInSecs", "estimatedDistanceInMeters",
                      "estimatedDistanceUnit", "estimateType", "avgTrainingSpeed"):
            seg.pop(field, None)
        number_steps(seg.get("workoutSteps") or [])
    return w
