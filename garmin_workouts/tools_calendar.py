"""Calendar and device tools: schedule, move, unschedule, list devices, send to a watch.

Calendar entries (with their schedule ids) come from get_training_calendar.
"""
from __future__ import annotations

from typing import Any, Callable

from .remote import (
    device_queue,
    err,
    fetch_workout,
    is_not_found,
    iso_date,
    primary_device_id,
    schedule_each,
    schedule_on,
)


def register(tool: Callable, get_client: Callable[[], Any]) -> None:

    @tool(read=False)
    def schedule_workout(workout_id: int, dates: list[str]) -> dict[str, Any]:
        """Put a library workout on the Garmin calendar on one or more dates
        (YYYY-MM-DD). Scheduling is the reliable way to get a workout onto the
        watch: it downloads at the next sync. Returns the schedule ids."""
        try:
            client = get_client()
            days = [iso_date(d) for d in dates]
            name = fetch_workout(client, workout_id).get("workoutName")
            done = schedule_each(client, workout_id, days)
            ok = not any("error" in d for d in done)
            return {"ok": ok, "workout_id": workout_id, "name": name, "scheduled": done}
        except Exception as e:
            return err(e)

    @tool(read=False, destructive=True, idempotent=True)
    def unschedule_workout(schedule_ids: list[int]) -> dict[str, Any]:
        """Remove calendar entries (schedule_id values from get_training_calendar).
        The workout itself stays in the library."""
        try:
            client = get_client()
            results = []
            for sid in schedule_ids:
                try:
                    info = client.get_scheduled_workout_by_id(int(sid)) or {}
                except Exception as e:
                    if is_not_found(e):
                        results.append({"schedule_id": sid, "removed": False, "not_found": True,
                                        "error": "no calendar entry with this id (already removed or stale)"})
                        continue
                    info = {}
                row = {"schedule_id": sid, "date": info.get("calendarDate"),
                       "name": (info.get("workout") or {}).get("workoutName")}
                try:
                    client.unschedule_workout(int(sid))
                    row["removed"] = True
                except Exception as e:
                    row["error"] = f"{type(e).__name__}: {e}"
                results.append(row)
            return {"ok": all(r.get("removed") for r in results), "results": results}
        except Exception as e:
            return err(e)

    @tool(read=False, destructive=True)
    def reschedule_workout(moves: list[dict[str, Any]]) -> dict[str, Any]:
        """Move calendar entries to new dates: [{"schedule_id": 123, "date": "YYYY-MM-DD"}, ...].

        Each move schedules the same workout on the new date first, then
        removes the old entry, so a failure never loses the session (at worst
        it is on both dates, and the result says so). Swap two days by moving
        each entry to the other's date in one call."""
        try:
            client = get_client()
            plan = [(int(mv["schedule_id"]), iso_date(mv["date"])) for mv in moves]  # validate first
            results = []
            for sid, day in plan:
                row: dict[str, Any] = {"old_schedule_id": sid, "to": day}
                results.append(row)
                try:
                    info = client.get_scheduled_workout_by_id(sid) or {}
                    wid = (info.get("workout") or {}).get("workoutId") or info.get("workoutId")
                    row.update({"workout_id": wid, "name": (info.get("workout") or {}).get("workoutName"),
                                "from": info.get("calendarDate")})
                    if not wid:
                        raise ValueError(f"schedule {sid} not found")
                    row["new_schedule_id"] = schedule_on(client, wid, day)["schedule_id"]
                except Exception as e:
                    row["error"] = f"not moved: {type(e).__name__}: {e}"
                    continue
                try:
                    client.unschedule_workout(sid)
                    row["moved"] = True
                except Exception as e:
                    row["error"] = (f"scheduled on {day} but the old entry could not be removed, so it is on "
                                    f"both dates: {type(e).__name__}: {e}")
            return {"ok": all(r.get("moved") for r in results), "moves": results}
        except Exception as e:
            return err(e)

    @tool(read=True)
    def list_devices() -> dict[str, Any]:
        """Registered Garmin devices (watches, scales, bike computers) with ids,
        the primary training device, and workouts waiting in the device queue.

        Use the watch's device id with send_workout_to_device: Garmin's own
        default target is the LAST-USED device, which can be a scale."""
        try:
            client = get_client()
            devices = [{k: d.get(k) for k in ("deviceId", "displayName", "productDisplayName",
                                               "deviceTypeSimpleName", "currentFirmwareVersion") if k in d}
                       for d in client.get_devices() or []]
            try:
                last = (client.get_device_last_used() or {}).get("userDeviceId")
            except Exception:
                last = None
            queue = device_queue(client)
            return {"devices": devices, "primary_training_device_id": primary_device_id(client),
                    "last_used_device_id": last,
                    "queued_workouts": [m for m in queue if m.get("type") == "workouts"],
                    "other_queued_messages": len([m for m in queue if m.get("type") != "workouts"])}
        except Exception as e:
            return err(e)

    @tool(read=False)
    def send_workout_to_device(workout_id: int, device_id: int = 0, force: bool = False) -> dict[str, Any]:
        """Queue a workout for download to a watch so it sits in the watch's
        saved workouts (not only on the calendar).

        device_id defaults to the primary training device (not Garmin's
        last-used device, which can be a scale). Skips the push if the same
        workout is already waiting for that device (duplicate pushes make
        duplicate copies) unless force=True. The watch downloads the current
        version at its next sync."""
        try:
            client = get_client()
            name = fetch_workout(client, workout_id).get("workoutName")
            device_id = device_id or primary_device_id(client) or 0
            if not device_id:
                return {"ok": False, "error": "no primary training device; pass device_id (see list_devices)"}
            pending = [m for m in device_queue(client) if str(m.get("workout_id")) == str(workout_id)
                       and str(m.get("device_id")) == str(device_id) and m.get("status") == "new"]
            if pending and not force:
                return {"ok": True, "skipped": "already queued for this device", "pending": pending}
            resp = client.push_workout_to_device(int(workout_id), int(device_id))
            return {"ok": True, "workout_id": workout_id, "name": name, "device_id": device_id,
                    "response": resp if isinstance(resp, (dict, list)) else str(resp)}
        except Exception as e:
            return err(e)
