"""Workout library tools: inspect, create, edit, clone, delete, restore, export."""
from __future__ import annotations

import json
import os
import re
from typing import Any, Callable

from . import backups
from .build import build_workout
from .catalog import TOKEN_DIR, search_exercises, valid_exercises
from .check import validate_workout
from .convert import workout_to_spec
from .edit import apply_operations, strip_for_create
from .remote import (
    account_units,
    device_queue,
    err,
    fetch_workout,
    iso_date,
    schedule_each,
    store_workout,
    workout_view,
)
from .spec import (
    EQUIPMENT_TYPES,
    STEP_TYPES,
    STROKE_TYPES,
    SWIM_INSTRUCTIONS,
    SpecError,
    norm_sport,
)
from .tree import number_steps, segment_steps

EXPORT_DIR = os.path.normpath(os.path.expanduser(
    os.environ.get("GARMIN_MCP_EXPORT_DIR", os.path.join(TOKEN_DIR, "exports"))))

STEP_SPEC_HELP = {
    "end_one_of": ["distance (+distance_unit km|mi|m|yd outside the pool)", "time ('m:ss' or seconds)",
                   "reps", "lap_button: true", "calories"],
    "rest_shorthand": "{'rest': 30} (timed) or {'rest': 'lap'} (press LAP to continue)",
    "repeat": "{'repeat': 4, 'steps': [...]} (optional 'skip_last_rest': true/false; default leaves Garmin's)",
    "type": sorted(k for k in STEP_TYPES if k != "repeat"),
    "target": ["{'hr': [130, 145]}", "{'hr_zone': 2}", "{'power': [200, 250]}", "{'power_zone': 3}",
               "{'cadence': [85, 95]}", "{'pace': ['5:30', '5:00'], 'per': 'km'}",
               "{'swim_intensity': 'easy'}"],
    "secondary_target": "same shapes as target (Garmin's swim templates use it for an intensity cue)",
    "swim": {"stroke": sorted(STROKE_TYPES), "equipment": sorted(EQUIPMENT_TYPES),
             "swim_intensity": sorted(SWIM_INSTRUCTIONS)},
    "strength": "exercise 'CATEGORY/NAME' (find_exercise), weight_lb / weight_kg (negative = assistance), "
                "bodyweight: true",
    "description": "text shown on the watch for the step; keep it under ~60 characters, target first",
}


READBACK_ERROR = "Garmin stored the workout differently than sent"


def checked(out: dict[str, Any], problems: list[str]) -> dict[str, Any]:
    """A write whose readback differs is not ok, but it did happen: say so."""
    if problems:
        out["ok"] = False
        out["error"] = READBACK_ERROR
        out["written"] = True
        out["note"] = ("The workout WAS saved (see workout_id); readback_problems lists what Garmin changed. "
                       "Inspect it, then fix it with edit_workout or undo with restore_workout.")
    return out


def repush_note(client: Any, workout_id: int) -> str:
    """Edits reach a scheduled workout at the next sync, but a copy saved on the
    watch (send_workout_to_device) stays old until it is sent again."""
    queued = [m for m in device_queue(client) if str(m.get("workout_id")) == str(workout_id)]
    if queued:
        return ("This workout is in the device send queue: the watch will get the OLD version. "
                "Call send_workout_to_device again so it gets the edited one.")
    return ("Sync the watch so it picks up the new version. If it was saved to the watch with "
            "send_workout_to_device, push it again: the saved copy does not update itself.")


def register(tool: Callable, get_client: Callable[[], Any]) -> None:

    @tool(read=True)
    def inspect_workout(workout_id: int, raw: bool = False, as_spec: bool = False) -> dict[str, Any]:
        """Show a library workout step by step, with the PATHS that edit_workout uses.

        Each step row has: path ("3", "3.2" = 2nd step inside repeat 3), type,
        end ("300 yd", "0:45", "15 reps", "lap button"), target, exercise
        (CATEGORY/NAME), weight, stroke/equipment and the description text
        shown on the watch. Also returns totals and warnings about patterns
        that misbehave on the watch (a rest at the end of a repeat group, two
        lap-button rests in a row, long step text, strength steps with no
        weight, kick sets on distance).

        as_spec=True also returns the workout in create_workout's step format
        ("spec": name, sport, description, pool, steps): edit it and pass it to
        create_workout, or to edit_workout as a replace_steps operation.
        raw=True also returns Garmin's full JSON.
        For a plain read of a workout's structure get_workout_detail is enough;
        use this one before editing.
        """
        try:
            w = fetch_workout(get_client(), workout_id)
            out = workout_view(w)
            out["warnings"] = validate_workout(w, valid_exercises())
            if as_spec:
                try:
                    out["spec"] = workout_to_spec(w)
                except SpecError as e:
                    out["spec_error"] = str(e)
            if raw:
                out["raw"] = w
            return out
        except Exception as e:
            return err(e)

    @tool(read=True)
    def find_exercise(query: str = "", category: str = "", limit: int = 40) -> dict[str, Any]:
        """Search the strength exercise names Garmin accepts (CATEGORY/NAME pairs).

        Strength steps need a category + exercise name; Garmin silently blanks
        a name that does not belong to its category. Words match the code name
        and the display name ("assisted pull", "hip thrust", "wall sit").
        No query and no category lists the categories.
        """
        try:
            return search_exercises(query, category, limit)
        except Exception as e:
            return err(e)

    @tool(read=True)
    def get_workout_types() -> dict[str, Any]:
        """Garmin's live tables of workout sports, step types, end conditions,
        targets, swim strokes, equipment and swim intensities (ids + keys),
        plus the step format create_workout accepts and the account's default
        units."""
        try:
            client = get_client()
            raw = client.connectapi("/workout-service/workout/types")
            out: dict[str, Any] = {}
            for k, v in (raw or {}).items():
                if isinstance(v, list):
                    out[k] = [{kk: vv for kk, vv in x.items() if kk.endswith(("Id", "Key"))} for x in v]
            out["step_spec_help"] = STEP_SPEC_HELP
            out["account_units"] = account_units(client)
            return out
        except Exception as e:
            return err(e)

    @tool(read=False)
    def create_workout(name: str, sport: str, steps: list[dict[str, Any]], description: str = "",
                       pool_length: float = 0, pool_unit: str = "", schedule_dates: list[str] | None = None,
                       weight_unit: str = "", dry_run: bool = False) -> dict[str, Any]:
        """Create a structured workout in the Garmin Connect library from a compact step list.

        sport: run, bike, swim, strength, cardio, hiit, yoga, pilates, mobility, other.
        Swim: pool_length (default 25) and pool_unit "yd" or "m" (default from
        the account's unit setting); swim distances are in the pool unit.

        Each step is an object (get_workout_types has the full reference):
          {"type": "warmup", "distance": 300, "description": "easy, breathe every 3"}
          {"repeat": 4, "steps": [{"distance": 100, "description": "on 2:00"}, {"rest": 15}]}
          {"rest": 60} / {"rest": "lap", "description": "GET KICKBOARD - press LAP"}
          {"time": "12:00", "target": {"hr": [130, 145]}}   (bike/run; also hr_zone,
              power [W], power_zone, cadence, pace ["5:30","5:00"] per km|mi|100m|100yd)
          {"exercise": "PULL_UP/BAND_ASSISTED_PULL_UP", "reps": 12, "weight_lb": -40,
           "description": "assisted pull-up, 40 lb support"}
          {"exercise": "PLANK/PLANK", "time": 45, "bodyweight": true}
          {"type": "cooldown", "time": 30, "exercise": "WARM_UP/STRETCH_QUAD"}
        End a step on exactly one of distance / time ("m:ss" or seconds) / reps /
        lap_button / calories. Types: warmup, interval (default), main, recovery,
        rest, cooldown, other. Swim extras: stroke (free, back, breast, fly, im,
        drill, any, mixed), equipment (fins, kickboard, paddles, pull_buoy, snorkel),
        swim_intensity (easy ... all_out). Strength: find valid exercise names with
        find_exercise; negative weight = machine assistance; bodyweight: true = 0.

        The description of each step is what the watch shows: keep it short,
        target first. Watches skip the LAST rest of a repeat group, so a rest
        you need after a group goes outside it.

        schedule_dates: optional ["YYYY-MM-DD", ...] to put it on the calendar.
        weight_unit: "lb" or "kg" for strength weights (default from the
        account's unit setting; inspect_workout(as_spec=True) reports it).
        dry_run=True returns the built workout and warnings without saving.
        To change an existing workout use edit_workout: it keeps the id, and
        copies fill up the watch's workout storage.
        """
        try:
            client = get_client()
            dates = [iso_date(d) for d in schedule_dates or []]  # validate before writing anything
            units = account_units(client)
            notes = []
            if norm_sport(sport) == "swimming" and not pool_unit:
                pool_unit = units["pool_unit"]
                notes.append(f"pool unit not given; used {pool_unit} from the account's unit setting")
            payload, warnings = build_workout(
                name, sport, steps, description or None, pool_length or None, pool_unit or None,
                valid_exercises(), weight_unit or units["weight_unit"])
            if dry_run:
                return {"dry_run": True, "workout": workout_view(payload), "warnings": warnings,
                        "notes": notes, "payload": payload}
            stored, problems = store_workout(client, payload, None)
            out = checked({"ok": True, "workout_id": stored.get("workoutId"), "workout": workout_view(stored),
                           "warnings": warnings, "notes": notes, "readback_problems": problems}, problems)
            if dates:
                out["scheduled"] = schedule_each(client, stored["workoutId"], dates)
                if any("error" in s for s in out["scheduled"]):
                    out["ok"] = False
                    msg = "workout created, but scheduling failed on some dates (see scheduled)"
                    out["error"] = f"{out['error']}; {msg}" if out.get("error") else msg
            out["next"] = ("The watch downloads it at its next sync once it is scheduled "
                           "(or sent with send_workout_to_device).")
            return out
        except Exception as e:
            return err(e)

    @tool(read=False, destructive=True)
    def edit_workout(workout_id: int, operations: list[dict[str, Any]], dry_run: bool = False) -> dict[str, Any]:
        """Edit a library workout IN PLACE (same id; calendar entries keep pointing at it).

        Run inspect_workout first: operations address steps by path ("3",
        "3.2" = 2nd step inside repeat 3) or by "match". Operations run in order
        and each sees the result of the previous one. Supported ops:

          {"op": "rename", "name": "Swim - 3x(4x100) r10"}
          {"op": "set_description", "text": "..."}          (workout description)
          {"op": "update_step", "path": "4.2", "set": {"rest": 10, "description": "10 s"}}
          {"op": "update_step", "match": {"type": "rest", "value": 15}, "within": "4",
           "all": true, "set": {"rest": 10}}
          {"op": "update_step", "match": {"exercise": "BAND_ASSISTED_PULL_UP"},
           "all": true, "set": {"reps": 15, "weight_lb": -30}}
          {"op": "insert_step", "after": "5", "step": {"rest": "lap",
           "description": "CHANGE STATION - press LAP"}}         (adding rest breaks)
          {"op": "insert_step", "before": {"match": {"exercise": "ROW/SEATED_CABLE_ROW"}},
           "step": {"exercise": "PLANK/SIDE_PLANK", "time": 30, "bodyweight": true}}
          {"op": "insert_step", "at": "end", "steps": [...]}
          {"op": "remove_step", "path": "7"}  / {"op": "remove_step", "match": {...}, "all": true}
          {"op": "move_step", "path": "6", "after": "8"}       (also into or out of repeats)
          {"op": "set_repeat", "path": "4", "iterations": 5}
          {"op": "wrap_in_repeat", "paths": ["5", "6"], "iterations": 3}
          {"op": "unwrap_repeat", "path": "4"}
          {"op": "replace_steps", "steps": [...]}            (full rebuild, same id)
          {"op": "set_pool", "length": 25, "unit": "yd"}
          {"op": "replace_text", "old": "45 s", "new": "60 s"}   (step texts; narrow with
           path / paths / match / within; "include_workout": true also edits the
           workout description; fails if "old" is found nowhere)

        "set" accepts the same keys as a create_workout step; null clears a
        field ({"description": null}, {"weight_lb": null}, {"target": null}).
        For a repeat group: repeat, skip_last_rest. match keys:
        description_contains, exercise, category, type, end (condition key),
        value; narrow with "within": path.

        All or nothing: if any operation fails, nothing is saved. Paths are
        strings ("1.10" is not "1.1"). Backs up the current version first,
        then saves and reads it back; ok is false if Garmin stored something
        different (the write still happened). Warns when a changed number
        (time, reps, weight in lb or kg, repeat count) still appears in step
        text. dry_run=True shows the change log and resulting steps without
        saving. Tell the user to sync the watch, and to send it again with
        send_workout_to_device if a copy was saved on the watch.
        """
        try:
            client = get_client()
            current = fetch_workout(client, workout_id)
            edited = json.loads(json.dumps(current))
            changes, warnings = apply_operations(edited, operations, valid_exercises())
            if dry_run:
                return {"dry_run": True, "changes": changes, "warnings": warnings,
                        "workout": workout_view(edited)}
            backup = backups.write_backup("workout", workout_id, current)
            stored, problems = store_workout(client, edited, int(workout_id))
            return checked({"ok": True, "workout_id": int(workout_id), "changes": changes, "backup": backup,
                            "warnings": warnings, "readback_problems": problems, "workout": workout_view(stored),
                            "next": repush_note(client, workout_id)}, problems)
        except Exception as e:
            return err(e)

    @tool(read=False)
    def clone_workout(workout_id: int, new_name: str, operations: list[dict[str, Any]] | None = None,
                      dry_run: bool = False) -> dict[str, Any]:
        """Copy a library workout under a new name, optionally applying
        edit_workout operations to the copy. Prefer edit_workout for changing
        a workout: every copy takes a slot on the watch."""
        try:
            client = get_client()
            src = fetch_workout(client, workout_id)
            copy_ = strip_for_create(src)
            copy_["workoutName"] = new_name
            changes = [f"cloned from {workout_id} ({src.get('workoutName')!r})"]
            warnings: list[str] = []
            if operations:
                more, warnings = apply_operations(copy_, operations, valid_exercises())
                changes += more
            if dry_run:
                return {"dry_run": True, "changes": changes, "warnings": warnings, "workout": workout_view(copy_)}
            stored, problems = store_workout(client, copy_, None)
            return checked({"ok": True, "workout_id": stored.get("workoutId"), "changes": changes,
                            "warnings": warnings, "readback_problems": problems}, problems)
        except Exception as e:
            return err(e)

    @tool(read=False, destructive=True)
    def delete_workout(workout_id: int, confirm: bool = False) -> dict[str, Any]:
        """Delete a workout from the Garmin library (it leaves the watch at the
        next sync). Requires confirm=True and the user's explicit approval for
        this specific workout. A full backup is written first; restore_workout
        can recreate it, but with a new id and without its calendar entries."""
        try:
            client = get_client()
            current = fetch_workout(client, workout_id)
            if not confirm:
                return {"ok": False, "workout_id": workout_id, "name": current.get("workoutName"),
                        "error": "not deleted: pass confirm=True once the user has approved deleting this workout"}
            backup = backups.write_backup("workout", workout_id, current, "predelete")
            client.delete_workout(int(workout_id))
            return {"ok": True, "deleted": int(workout_id), "name": current.get("workoutName"), "backup": backup}
        except Exception as e:
            return err(e)

    @tool(read=False, destructive=True)
    def restore_workout(backup_path: str = "", workout_id: int = 0, as_new: bool = False,
                        dry_run: bool = False) -> dict[str, Any]:
        """Undo a change by restoring a workout from a backup the write tools saved.

        Without backup_path it lists the backups (newest first), optionally only
        those for workout_id. With backup_path it overwrites the original
        workout id with the backup; as_new=True (or when the original was
        deleted) creates a new workout from it instead. The current version is
        backed up first.
        """
        try:
            if not backup_path:
                found = backups.list_backups(workout_id)
                return {"backup_dir": backups.BACKUP_DIR, "count": len(found), "backups": found,
                        "next": "pass one of these as backup_path to restore it"}
            if not os.path.basename(backup_path).startswith("workout-"):
                return {"ok": False, "error": "restore_workout only restores workout backups (workout-*.json)"}
            data = backups.load_backup(backup_path)
            if not isinstance(data, dict) or not data.get("workoutSegments"):
                return {"ok": False, "error": "that file is not a workout backup"}
            wid = data.get("workoutId")
            client = get_client()
            current: dict[str, Any] = {}
            if wid and not as_new:
                try:
                    current = fetch_workout(client, wid)
                except Exception as e:
                    # Garmin answers 403 (or 404) for a workout that no longer exists;
                    # anything else (network, rate limit) must not turn into a duplicate.
                    if not re.search(r"\b40[34]\b", str(e)) and type(e).__name__ != "GarminConnectNotFoundError":
                        raise
                    current = {}
            if dry_run:
                return {"dry_run": True, "target": wid if current else "new workout", "workout": workout_view(data)}
            if current:
                backup = backups.write_backup("workout", wid, current, "prerestore")
                payload = json.loads(json.dumps(data))
                number_steps(segment_steps(payload))
                _, problems = store_workout(client, payload, int(wid))
                return checked({"ok": True, "workout_id": wid, "restored_from": backup_path, "backup": backup,
                                "readback_problems": problems, "next": repush_note(client, wid)}, problems)
            stored, problems = store_workout(client, strip_for_create(data), None)
            return checked({"ok": True, "workout_id": stored.get("workoutId"), "restored_from": backup_path,
                            "created_as_new": True, "readback_problems": problems}, problems)
        except Exception as e:
            return err(e)

    @tool(read=True)
    def export_workout_fit(workout_id: int) -> dict[str, Any]:
        """Save a library workout as a FIT file (Garmin's own export) to share
        it or copy it onto a watch over USB (GARMIN/NewFiles). Changes nothing
        on Garmin; writes a local file in GARMIN_MCP_EXPORT_DIR (default
        ~/.garminconnect/exports)."""
        try:
            client = get_client()
            name = fetch_workout(client, workout_id).get("workoutName") or str(workout_id)
            data = client.download_workout(int(workout_id))
            os.makedirs(EXPORT_DIR, exist_ok=True)
            safe = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("_")[:60] or "workout"
            path = os.path.join(EXPORT_DIR, f"{safe}-{workout_id}.fit")
            with open(path, "wb") as fh:
                fh.write(data)
            return {"ok": True, "workout_id": workout_id, "name": name, "path": path, "bytes": len(data)}
        except Exception as e:
            return err(e)
