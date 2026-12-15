"""Walk and address the step tree of a Garmin workout (paths like "3.2")."""
from __future__ import annotations

from typing import Any, Iterable

from .spec import SpecError


def segment_steps(workout: dict[str, Any]) -> list[dict[str, Any]]:
    segments = workout.get("workoutSegments") or []
    if not segments:
        raise SpecError("workout has no segments")
    if len(segments) > 1:
        raise SpecError("multi-segment (multisport) workouts are not supported by the editor")
    return segments[0].setdefault("workoutSteps", [])


def number_steps(steps: list[dict[str, Any]]) -> None:
    """Depth-first stepOrder, cleared stepIds, Garmin-native childStepId."""
    counter = [0]
    group = [0]

    def walk(items: list[dict[str, Any]], parent_group: int | None) -> None:
        for s in items:
            counter[0] += 1
            s["stepOrder"] = counter[0]
            s["stepId"] = None
            if s.get("type") == "RepeatGroupDTO":
                group[0] += 1
                gid = group[0]
                s["childStepId"] = gid
                walk(s.setdefault("workoutSteps", []), gid)
            else:
                s["childStepId"] = parent_group

    walk(steps, None)


def iter_steps(steps: list[dict[str, Any]], prefix: str = "") -> Iterable[tuple[str, dict[str, Any], list[dict[str, Any]], int]]:
    """Yield (path, step, parent_list, index) depth-first. Paths are 1-based: '3', '3.2'."""
    for i, s in enumerate(steps):
        path = f"{prefix}{i + 1}"
        yield path, s, steps, i
        if s.get("type") == "RepeatGroupDTO":
            yield from iter_steps(s.get("workoutSteps") or [], path + ".")


def norm_path(path: Any) -> str:
    """Paths are strings like "3" or "3.10"; a JSON number like 3.10 would lose
    its trailing zero (and hit step 3.1), so only whole numbers are accepted bare."""
    if isinstance(path, bool):
        raise SpecError(f"step path must be a string like '3.2', got {path!r}")
    if isinstance(path, int):
        return str(path)
    if not isinstance(path, str):
        raise SpecError(f"step path must be a string like '3.2' (quoted, so '1.10' stays 1.10), got {path!r}")
    return path.strip()


def get_by_path(steps: list[dict[str, Any]], path: Any) -> tuple[dict[str, Any], list[dict[str, Any]], int]:
    path = norm_path(path)
    for p, s, parent, i in iter_steps(steps):
        if p == path:
            return s, parent, i
    raise SpecError(f"no step at path {path!r}; run inspect_workout to see paths")
