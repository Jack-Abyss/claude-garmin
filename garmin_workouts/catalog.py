"""Strength exercise names Garmin accepts: FIT SDK taxonomy + Garmin's web catalog.

Garmin validates a workout step's ``category`` + ``exerciseName`` pair against
the FIT exercise taxonomy. Its public web catalog (used for display names) is a
subset: FLYE/FACE_DOWN_INCLINE_REVERSE_FLYE or HYPEREXTENSION/COBRA are valid
on workouts but missing there, so both sources are merged.
"""
from __future__ import annotations

import json
import logging
import os
import re
import time
import urllib.request
from typing import Any

log = logging.getLogger("garmin-mcp")

TOKEN_DIR = os.path.normpath(os.path.expanduser(os.environ.get("GARMINTOKENS", "~/.garminconnect")))
CATALOG_CACHE = os.path.join(TOKEN_DIR, "exercise_catalog.json")
CATALOG_URL = "https://connect.garmin.com/web-data/exercises/Exercises.json"
NAMES_URL = "https://connect.garmin.com/web-translations/exercise_types/exercise_types.properties"
CATALOG_MAX_AGE_S = 7 * 24 * 3600

SEARCH_SYNONYMS = {
    "wall sit": "wall squat", "pullup": "pull up", "pull-up": "pull up", "pushup": "push up",
    "push-up": "push up", "chinup": "chin up", "situp": "sit up", "rdl": "romanian deadlift",
    "hip thrust": "hip raise", "glute bridge": "hip raise", "fly": "flye", "flyes": "flye",
    "bike": "stationary bike", "stairmaster": "stair stepper",
}


def _http_get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "claude-garmin-mcp"})
    with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310 - fixed https URLs
        return resp.read()


def load_web_catalog(refresh: bool = False) -> dict[str, Any]:
    """Garmin's public exercise catalog, cached for a week.

    Returns {"categories": {CAT: [NAME, ...]}, "names": {KEY: display name},
    "muscles": {"CAT/NAME": [primary muscles]}}.
    """
    if not refresh and os.path.isfile(CATALOG_CACHE):
        try:
            with open(CATALOG_CACHE, encoding="utf-8") as fh:
                cached = json.load(fh)
            if time.time() - cached.get("fetched_at", 0) < CATALOG_MAX_AGE_S:
                return cached
        except (OSError, ValueError):
            pass
    try:
        raw = json.loads(_http_get(CATALOG_URL))
        categories: dict[str, list[str]] = {}
        muscles: dict[str, list[str]] = {}
        for cat, body in (raw.get("categories") or {}).items():
            exercises = (body or {}).get("exercises") or {}
            categories[cat] = sorted(exercises)
            for name, info in exercises.items():
                prim = (info or {}).get("primaryMuscles") or []
                if prim:
                    muscles[f"{cat}/{name}"] = prim
        names: dict[str, str] = {}
        try:
            for line in _http_get(NAMES_URL).decode("utf-8", "replace").splitlines():
                m = re.match(r"(category_type|exercise_type)_([A-Z0-9_]+)=(.*)", line.strip())
                if m:
                    names[m.group(2)] = m.group(3).strip()
        except Exception as e:  # display names are optional
            log.debug("exercise display names unavailable: %s", e)
        data = {"fetched_at": time.time(), "categories": categories, "names": names, "muscles": muscles}
        os.makedirs(TOKEN_DIR, exist_ok=True)
        with open(CATALOG_CACHE, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        return data
    except Exception as e:
        if os.path.isfile(CATALOG_CACHE):
            log.warning("exercise catalog refresh failed (%s); using the stale cache", e)
            with open(CATALOG_CACHE, encoding="utf-8") as fh:
                return json.load(fh)
        raise RuntimeError(f"could not load Garmin's exercise catalog: {e}") from e


def fit_sdk_catalog() -> dict[str, list[str]]:
    """The FIT SDK exercise taxonomy, or {} when garmin-fit-sdk is not installed."""
    try:
        from garmin_fit_sdk import Profile
    except ImportError:
        return {}
    types = Profile["types"]
    out: dict[str, list[str]] = {}
    for cat in (types.get("exercise_category") or {}).values():
        if cat == "unknown":
            continue
        names = types.get(f"{cat}_exercise_name") or {}
        out[cat.upper()] = sorted(str(v).upper() for v in names.values())
    return out


# Categories whose generic name (CAT/CAT) is a real FIT SDK exercise. Garmin also
# lists CORE/CORE, LEG_RAISE/LEG_RAISE, CARRY/CARRY, ... in its web catalog, but
# stores those names blank (verified live), so only these keep a CAT/CAT name.
FIT_GENERIC_NAMES = frozenset({
    "BIKE", "CRUNCH", "ELLIPTICAL", "FLOOR_CLIMB", "HIP_RAISE", "LEG_CURL", "LUNGE", "PLANK",
    "PULL_UP", "PUSH_UP", "ROW", "RUN", "SIT_UP", "SQUAT", "STAIR_STEPPER",
})


_FIT_GENERIC: frozenset[str] | None = None


def keeps_generic_name(category: str) -> bool:
    """False when Garmin would store CATEGORY/CATEGORY as the bare category."""
    global _FIT_GENERIC
    if _FIT_GENERIC is None:
        fit = fit_sdk_catalog()
        _FIT_GENERIC = frozenset(c for c, names in fit.items() if c in names) if fit else FIT_GENERIC_NAMES
    return category in _FIT_GENERIC


_VALID: dict[str, set[str]] | None = None


def valid_exercises() -> dict[str, set[str]] | None:
    """CATEGORY -> valid names (both sources merged), or None when neither is available."""
    global _VALID
    if _VALID is not None:
        return _VALID
    merged: dict[str, set[str]] = {c: set(n) for c, n in fit_sdk_catalog().items()}
    try:
        for c, names in load_web_catalog()["categories"].items():
            merged.setdefault(c, set()).update(names)
    except Exception as e:
        log.warning("Garmin web exercise catalog unavailable: %s", e)
    if not merged:
        log.warning("no exercise catalog available; exercise names will not be validated")
        return None
    _VALID = merged
    return merged


def search_exercises(query: str = "", category: str = "", limit: int = 40) -> dict[str, Any]:
    """Find CATEGORY/NAME pairs by words in the code or display name."""
    try:
        names = load_web_catalog().get("names", {})
    except Exception:
        names = {}
    cats = {c: sorted(n) for c, n in (valid_exercises() or {}).items()}
    if not query and not category:
        return {"categories": [f"{c} ({names.get(c, c)})" for c in sorted(cats)]}
    q = f" {query.lower()} "
    for a, b in SEARCH_SYNONYMS.items():
        q = q.replace(f" {a} ", f" {b} ")
    words = [w for w in re.split(r"[\s_/-]+", q.upper()) if w]

    def search(require_all: bool) -> list[str]:
        found = []
        for c, exercises in cats.items():
            if category and c != category.upper():
                continue
            for n in exercises:
                hay = f"{c} {n} {names.get(n, '')}".upper().replace("_", " ")
                if not words or (all if require_all else any)(w in hay for w in words):
                    found.append(f"{c}/{n} ({names.get(n, n.replace('_', ' ').title())})")
        return found

    hits = search(True)
    partial = False
    if not hits and len(words) > 1:
        hits, partial = search(False), True
        hits.sort(key=lambda h: -sum(w in h.upper().replace("_", " ") for w in words))
    return {"count": len(hits), "results": hits[: max(1, limit)], "truncated": len(hits) > limit,
            "partial_matches": partial,
            "hint": "pass the CATEGORY/NAME part as a step's 'exercise'; "
                    "a bare CATEGORY (e.g. 'WARM_UP') is also accepted"}
