"""Garmin workout type tables, units and small parsers (no network)."""
from __future__ import annotations

import math
import re
from typing import Any

# ---------------------------------------------------------------------------
# Garmin type tables (from GET /workout-service/workout/types)
# ---------------------------------------------------------------------------

SPORT_TYPES = {
    "running": 1, "cycling": 2, "other": 3, "swimming": 4,
    "strength_training": 5, "cardio_training": 6, "yoga": 7, "pilates": 8,
    "hiit": 9, "multi_sport": 10, "mobility": 11, "rucking": 13,
}
# Garmin's displayOrder for sports differs from the id (from /workout-service/workout/types).
SPORT_DISPLAY_ORDER = {
    "running": 1, "cycling": 2, "strength_training": 3, "swimming": 4, "multi_sport": 5,
    "cardio_training": 6, "hiit": 7, "yoga": 8, "pilates": 9, "mobility": 10, "rucking": 12, "other": 13,
}
SPORT_ALIASES = {
    "run": "running", "running": "running",
    "bike": "cycling", "ride": "cycling", "cycling": "cycling",
    "indoor_cycling": "cycling", "peloton": "cycling",
    "swim": "swimming", "swimming": "swimming", "pool": "swimming",
    "strength": "strength_training", "strength_training": "strength_training",
    "gym": "strength_training", "weights": "strength_training",
    "cardio": "cardio_training", "cardio_training": "cardio_training",
    "yoga": "yoga", "pilates": "pilates", "hiit": "hiit", "other": "other",
    "mobility": "mobility", "rucking": "rucking",
}

STEP_TYPES = {
    "warmup": 1, "cooldown": 2, "interval": 3, "recovery": 4, "rest": 5,
    "repeat": 6, "other": 7, "main": 8,
}
STEP_TYPE_ALIASES = {
    "warm_up": "warmup", "warm-up": "warmup", "wu": "warmup",
    "cool_down": "cooldown", "cool-down": "cooldown", "cd": "cooldown",
    "work": "interval", "active": "interval", "exercise": "interval",
}

CONDITION_TYPES = {
    "lap.button": 1, "time": 2, "distance": 3, "calories": 4, "power": 5,
    "heart.rate": 6, "iterations": 7, "fixed.rest": 8, "fixed.repetition": 9,
    "reps": 10,
}

TARGET_TYPES = {
    "no.target": 1, "power.zone": 2, "cadence": 3, "heart.rate.zone": 4,
    "speed.zone": 5, "pace.zone": 6, "grade": 7, "heart.rate.lap": 8,
    "resistance": 15, "swim.stroke": 14, "swim.css.offset": 17,
    "swim.instruction": 18, "instruction": 19,
}

STROKE_TYPES = {
    "any_stroke": 1, "backstroke": 2, "breaststroke": 3, "drill": 4, "fly": 5,
    "free": 6, "individual_medley": 7, "mixed": 8,
}
STROKE_ALIASES = {
    "any": "any_stroke", "choice": "any_stroke", "back": "backstroke",
    "breast": "breaststroke", "butterfly": "fly", "freestyle": "free",
    "im": "individual_medley", "medley": "individual_medley",
}

EQUIPMENT_TYPES = {"fins": 1, "kickboard": 2, "paddles": 3, "pull_buoy": 4, "snorkel": 5}
EQUIPMENT_ALIASES = {"board": "kickboard", "buoy": "pull_buoy", "pullbuoy": "pull_buoy",
                     "paddle": "paddles", "fin": "fins"}

SWIM_INSTRUCTIONS = {
    "recovery": 1, "very_easy": 2, "easy": 3, "moderate": 4, "hard": 5,
    "very_hard": 6, "all_out": 7, "fast": 8, "ascend": 9, "descend": 10,
}

UNITS = {
    "yard": {"unitId": 230, "unitKey": "yard", "factor": 91.44},
    "meter": {"unitId": 1, "unitKey": "meter", "factor": 100.0},
    "kilometer": {"unitId": 2, "unitKey": "kilometer", "factor": 100000.0},
    "mile": {"unitId": 4, "unitKey": "mile", "factor": 160934.4},
    "pound": {"unitId": 9, "unitKey": "pound", "factor": 453.59237},
    "kilogram": {"unitId": 8, "unitKey": "kilogram", "factor": 1000.0},
}
UNIT_ALIASES = {
    "yd": "yard", "yds": "yard", "yards": "yard", "yard": "yard",
    "m": "meter", "meters": "meter", "metre": "meter", "metres": "meter", "meter": "meter",
    "km": "kilometer", "kilometers": "kilometer", "kilometer": "kilometer",
    "mi": "mile", "miles": "mile", "mile": "mile",
}
METERS_PER = {"yard": 0.9144, "meter": 1.0, "kilometer": 1000.0, "mile": 1609.344}
LB_TO_KG = 0.45359237

# Server-owned fields stripped before creating a workout from an existing one.
SERVER_FIELDS = (
    "workoutId", "ownerId", "author", "createdDate", "updatedDate",
    "uploadTimestamp", "consumer", "consumerName", "consumerImageURL",
    "consumerWebsiteURL", "atpPlanId", "workoutNameI18nKey",
    "descriptionI18nKey", "shared", "sharedWithUsers", "trainingPlanId",
    "workoutSourceId", "workoutThumbnailUrl", "isSessionTransitionEnabled",
    "estimateType", "avgTrainingSpeed", "estimatedDistanceUnit",
    "estimatedDurationInSecs", "estimatedDistanceInMeters",
)

WATCH_TEXT_LIMIT = 60  # longer step descriptions may spill onto a second screen

STEP_SPEC_KEYS = {
    "type", "description", "distance", "distance_unit", "time", "reps",
    "lap_button", "calories", "rest", "target", "stroke", "equipment",
    "exercise", "weight_lb", "weight_kg", "bodyweight", "repeat", "steps",
    "skip_last_rest", "swim_intensity", "secondary_target", "weight_unit",
}


class SpecError(ValueError):
    """Raised for an invalid step spec or edit operation."""


# ---------------------------------------------------------------------------
# Small parsers
# ---------------------------------------------------------------------------

def norm_key(value: Any) -> str:
    return str(value).strip().lower().replace(" ", "_")


def number(value: Any, what: str = "value") -> float:
    """A finite float from a JSON number or numeric string; SpecError otherwise."""
    if isinstance(value, bool) or value is None:
        raise SpecError(f"{what} must be a number, got {value!r}")
    try:
        out = float(value)
    except (TypeError, ValueError, OverflowError):
        raise SpecError(f"{what} must be a number, got {value!r}"[:200]) from None
    if not math.isfinite(out):
        raise SpecError(f"{what} must be a finite number, got {value!r}"[:200])
    return out


def whole(value: Any, what: str = "value", minimum: int = 1) -> int:
    """A whole number >= minimum (rejects 2.5, True, inf, huge values)."""
    out = number(value, what)
    if out != int(out):
        raise SpecError(f"{what} must be a whole number, got {value!r}")
    if out < minimum:
        raise SpecError(f"{what} must be >= {minimum}, got {value!r}")
    if out > 1_000_000:
        raise SpecError(f"{what} is too large: {value!r}"[:200])
    return int(out)


MAX_SECONDS = 24 * 3600.0


def parse_seconds(value: Any) -> float:
    """Accept 45, 45.0, "45", "0:45", "1:30", "1:02:00", "90s", "2m"."""
    if isinstance(value, bool) or value is None:
        raise SpecError(f"cannot parse time {value!r} (use seconds or m:ss)")
    if isinstance(value, (int, float)):
        out = number(value, "time")
    else:
        text = str(value).strip().lower()
        match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(s|sec|secs|m|min|mins|h|hr)?", text)
        parts = text.split(":")
        if match:
            num = float(match.group(1))
            unit = match.group(2) or "s"
            out = num * (3600 if unit.startswith("h") else 60 if unit.startswith("m") else 1)
        elif 2 <= len(parts) <= 3 and all(re.fullmatch(r"\d+(\.\d+)?", p) for p in parts):
            if any(float(p) >= 60 for p in parts[1:]):
                raise SpecError(f"cannot parse time {value!r}: minutes and seconds must be below 60")
            out = 0.0
            for part in parts:
                out = out * 60 + float(part)
        else:
            raise SpecError(f"cannot parse time {value!r} (use seconds or m:ss)"[:200])
    if out < 0:
        raise SpecError(f"time must be positive, got {value!r}")
    if out > MAX_SECONDS:
        raise SpecError(f"time {value!r} is longer than 24 hours"[:200])
    return out


def fmt_seconds(seconds: float | None) -> str | None:
    if seconds is None:
        return None
    seconds = float(seconds)
    sign = "-" if seconds < 0 else ""
    seconds = round(abs(seconds), 1)  # before divmod, so 299.96 shows 5:00, not 4:60
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    s_txt = f"{s:04.1f}" if abs(s - round(s)) > 0.05 else f"{int(round(s)):02d}"
    if h:
        return f"{sign}{int(h)}:{int(m):02d}:{s_txt}"
    return f"{sign}{int(m)}:{s_txt}"


def norm_sport(sport: str) -> str:
    key = SPORT_ALIASES.get(norm_key(sport))
    if not key:
        raise SpecError(f"unknown sport {sport!r}; use one of {sorted(SPORT_TYPES)}")
    return key


def norm_unit(unit: Any) -> str:
    if not isinstance(unit, str):
        raise SpecError(f"distance unit must be text like 'yd' or 'km', got {unit!r}")
    key = UNIT_ALIASES.get(norm_key(unit))
    if not key:
        raise SpecError(f"unknown distance unit {unit!r}; use yd, m, km or mi")
    return key


def type_dict(kind: str, key: str) -> dict[str, Any]:
    if kind == "step":
        return {"stepTypeId": STEP_TYPES[key], "stepTypeKey": key, "displayOrder": STEP_TYPES[key]}
    if kind == "sport":
        return {"sportTypeId": SPORT_TYPES[key], "sportTypeKey": key,
                "displayOrder": SPORT_DISPLAY_ORDER.get(key, SPORT_TYPES[key])}
    if kind == "condition":
        cid = CONDITION_TYPES[key]
        return {"conditionTypeId": cid, "conditionTypeKey": key, "displayOrder": cid,
                "displayable": key != "iterations"}
    if kind == "target":
        tid = TARGET_TYPES[key]
        return {"workoutTargetTypeId": tid, "workoutTargetTypeKey": key, "displayOrder": tid}
    if kind == "stroke":
        return {"strokeTypeId": STROKE_TYPES[key], "strokeTypeKey": key, "displayOrder": STROKE_TYPES[key]}
    if kind == "equipment":
        return {"equipmentTypeId": EQUIPMENT_TYPES[key], "equipmentTypeKey": key,
                "displayOrder": EQUIPMENT_TYPES[key]}
    raise KeyError(kind)


NO_STROKE = {"strokeTypeId": 0, "strokeTypeKey": None, "displayOrder": 0}
NO_EQUIPMENT = {"equipmentTypeId": 0, "equipmentTypeKey": None, "displayOrder": 0}


PACE_PER_METERS = {"km": 1000.0, "mi": 1609.344, "100m": 100.0, "100yd": 91.44,
                   "500m": 500.0, "400m": 400.0}


def pace_to_mps(pace: Any, per: str) -> float:
    """'5:00' per km -> m/s. per: km, mi, 100m, 100yd, 500m."""
    secs = parse_seconds(pace)
    per_key = norm_key(per)
    meters = PACE_PER_METERS.get(per_key)
    if meters is None:
        raise SpecError(f"pace 'per' must be one of km, mi, 100m, 100yd, 500m, 400m (got {per!r})")
    if secs <= 0:
        raise SpecError("pace must be > 0")
    return meters / secs


def fmt_pace(seconds: float) -> str:
    """m:ss.sss with trailing zeros dropped: precise enough to rebuild the same m/s."""
    m, s = divmod(round(float(seconds), 3), 60)
    txt = f"{s:06.3f}".rstrip("0").rstrip(".")
    if "." not in txt and len(txt) < 2:
        txt = txt.zfill(2)
    return f"{int(m)}:{txt}"


def swim_pace_per(pool_unit: str | None) -> str:
    return "100yd" if pool_unit == "yard" else "100m"


def fmt_num(v: float) -> str:
    return f"{v:g}" if abs(v - round(v)) > 1e-6 else str(int(round(v)))


class BuildContext:
    """Workout-wide settings a step needs (sport, pool unit, catalog)."""

    def __init__(self, sport: str, pool_unit: str | None = None,
                 catalog: dict[str, set[str]] | None = None,
                 weight_unit: str = "pound") -> None:
        self.sport = sport
        self.pool_unit = pool_unit
        self.catalog = catalog
        self.weight_unit = weight_unit
        self.warnings: list[str] = []
        self.repeat_changes: list[tuple[dict[str, Any], int, int]] = []

    @property
    def is_swim(self) -> bool:
        return self.sport == "swimming"

    @property
    def is_strength(self) -> bool:
        return self.sport in ("strength_training", "hiit", "cardio_training", "mobility",
                              "yoga", "pilates")


def workout_context(workout: dict[str, Any], catalog: dict[str, set[str]] | None) -> BuildContext:
    sport = (workout.get("sportType") or {}).get("sportTypeKey") or "other"
    unit = ((workout.get("poolLengthUnit") or {}).get("unitKey")) if sport == "swimming" else None
    return BuildContext(sport, unit, catalog, workout_weight_unit(workout))


def workout_weight_unit(workout: dict[str, Any]) -> str:
    """The weight unit a workout already uses (most common on its steps), default pound."""
    counts: dict[str, int] = {}

    def walk(steps: list[dict[str, Any]]) -> None:
        for s in steps:
            key = (s.get("weightUnit") or {}).get("unitKey")
            if key in ("pound", "kilogram"):
                counts[key] = counts.get(key, 0) + 1
            walk(s.get("workoutSteps") or [])

    for seg in workout.get("workoutSegments") or []:
        walk(seg.get("workoutSteps") or [])
    return max(counts, key=counts.get) if counts else "pound"
