"""Garmin Connect calls shared by the tool modules."""
from __future__ import annotations

import os
import re
from datetime import date
from typing import Any

from .check import inspect_tree, workout_summary
from .convert import verify_readback

DEVICE_QUEUE_PATH = "/device-service/devicemessage/messages"


def read_only() -> bool:
    """GARMIN_MCP_READ_ONLY=1 registers no tool that changes Garmin data."""
    return os.environ.get("GARMIN_MCP_READ_ONLY", "").strip().lower() in ("1", "true", "yes")


def err(e: Exception) -> dict[str, Any]:
    return {"ok": False, "error": f"{type(e).__name__}: {e}"}


def iso_date(d: str) -> str:
    try:
        return date.fromisoformat(d).isoformat()
    except ValueError as e:
        raise ValueError(f"dates must be YYYY-MM-DD, got {d!r}") from e


def fetch_workout(client: Any, workout_id: int) -> dict[str, Any]:
    w = client.get_workout_by_id(int(workout_id))
    if not isinstance(w, dict) or not w.get("workoutSegments"):
        raise ValueError(f"workout {workout_id} not found")
    return w


def workout_view(w: dict[str, Any]) -> dict[str, Any]:
    """Summary + step rows, the shape every workout tool returns."""
    return {**workout_summary(w), "steps": inspect_tree(w)}


def store_workout(client: Any, payload: dict[str, Any],
                  workout_id: int | None) -> tuple[dict[str, Any], list[str]]:
    """Create (workout_id None) or overwrite a workout, read it back, and list differences."""
    if workout_id is None:
        resp = client.upload_workout(payload)
        new_id = resp.get("workoutId") if isinstance(resp, dict) else None
        if not new_id:
            raise RuntimeError(f"Garmin did not return a workoutId: {str(resp)[:300]}")
    else:
        client.update_workout(int(workout_id), payload)
        new_id = int(workout_id)
    stored = fetch_workout(client, new_id)
    return stored, verify_readback(payload, stored)


def is_not_found(e: Exception) -> bool:
    """Garmin answers 404 (or 403) for ids that do not exist (any more)."""
    return "NotFound" in type(e).__name__ or bool(re.search(r"\b40[34]\b", str(e)))


def find_schedule_ids(client: Any, workout_id: int, day: str) -> list[int]:
    """Calendar entries of workout_id on day."""
    y, m = int(day[:4]), int(day[5:7])
    raw = client.get_scheduled_workouts(y, m) or {}
    items = raw.get("calendarItems") if isinstance(raw, dict) else raw
    ids = [it.get("id") for it in items or [] if isinstance(it, dict) and it.get("itemType") == "workout"
           and str(it.get("date") or "")[:10] == day and it.get("workoutId") == int(workout_id) and it.get("id")]
    return sorted(ids)


def schedule_on(client: Any, workout_id: int, day: str) -> dict[str, Any]:
    day = iso_date(day)
    resp = client.schedule_workout(int(workout_id), day)
    sid = None
    if isinstance(resp, dict):
        sid = resp.get("workoutScheduleId") or resp.get("scheduleId") or resp.get("id")
    out: dict[str, Any] = {"date": day, "schedule_id": sid}
    if sid is None:
        # Garmin sometimes answers 204 with no body: find the new entry instead.
        try:
            found = find_schedule_ids(client, workout_id, day)
        except Exception:
            found = []
        if len(found) == 1:
            out["schedule_id"] = found[0]
        else:
            out["warning"] = ("scheduled, but Garmin returned no schedule id"
                              + (f" and the workout is on this day {len(found)} times (ids {found})" if found else "")
                              + "; check get_training_calendar before moving or removing this entry")
    return out


def schedule_each(client: Any, workout_id: int, dates: list[str]) -> list[dict[str, Any]]:
    """Schedule on each date; a failure on one date is reported, not raised."""
    out = []
    for d in dates:
        try:
            out.append(schedule_on(client, workout_id, d))
        except Exception as e:
            out.append({"date": d, "error": f"{type(e).__name__}: {e}"})
    return out


def device_queue(client: Any) -> list[dict[str, Any]]:
    """Messages waiting for devices (workouts, software updates, ...)."""
    try:
        raw = client.connectapi(DEVICE_QUEUE_PATH) or {}
    except Exception:
        return []
    out = []
    for msg in raw.get("messages", []) if isinstance(raw, dict) else []:
        meta = msg.get("metaData") or {}
        out.append({
            "message_id": msg.get("messageId"), "type": msg.get("messageType"),
            "status": msg.get("messageStatus"), "device_id": msg.get("deviceId"),
            "device": msg.get("deviceName"),
            "workout_id": meta.get("metaDataId") or msg.get("metaDataId"),
            "name": msg.get("messageName") or msg.get("fileName"),
        })
    return out


def primary_device_id(client: Any) -> int | None:
    try:
        prim = (client.get_primary_training_device() or {}).get("PrimaryTrainingDevice") or {}
        return prim.get("deviceId")
    except Exception:
        return None


_UNITS: dict[str, str] | None = None


def account_units(client: Any) -> dict[str, str]:
    """Defaults from the account's unit setting: pool unit and strength weight unit."""
    global _UNITS
    if _UNITS is None:
        try:
            system = client.get_unit_system() or ""
        except Exception:
            system = ""
        us = system == "statute_us"  # US pools are mostly 25 yd; everyone else lifts in kg
        _UNITS = {"system": system or "unknown",
                  "pool_unit": "yard" if us else "meter",
                  "weight_unit": "pound" if us else "kilogram"}
    return _UNITS
