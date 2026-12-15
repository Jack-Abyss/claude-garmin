"""JSON backups written before every change to a Garmin object."""
from __future__ import annotations

import json
import os
from datetime import datetime
from typing import Any

BACKUP_DIR = os.path.normpath(os.path.expanduser(
    os.environ.get("GARMIN_MCP_BACKUP_DIR", "~/.garminconnect/backups")))


def write_backup(kind: str, obj_id: Any, payload: Any, label: str = "") -> str:
    """Save ``payload`` as ``{kind}-{id}-{YYYYmmdd-HHMMSS}[-label].json`` and return the path."""
    os.makedirs(BACKUP_DIR, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    suffix = f"-{label}" if label else ""
    path = os.path.join(BACKUP_DIR, f"{kind}-{obj_id}-{stamp}{suffix}.json")
    n = 1
    while os.path.exists(path):
        n += 1
        path = os.path.join(BACKUP_DIR, f"{kind}-{obj_id}-{stamp}{suffix}-{n}.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=1)
    return path


def list_backups(object_id: int = 0, limit: int = 30) -> list[str]:
    """Backup paths, newest first, optionally only for one workout/activity id."""
    if not os.path.isdir(BACKUP_DIR):
        return []
    files = [f for f in os.listdir(BACKUP_DIR) if f.endswith(".json")]
    if object_id:
        files = [f for f in files if f"-{object_id}-" in f]
    files.sort(key=lambda f: os.path.getmtime(os.path.join(BACKUP_DIR, f)), reverse=True)
    return [os.path.join(BACKUP_DIR, f) for f in files[: max(1, limit)]]


def load_backup(path: str) -> dict[str, Any]:
    """Read a backup; only files inside BACKUP_DIR are accepted."""
    full = os.path.abspath(os.path.expanduser(path))
    if os.path.commonpath([full, BACKUP_DIR]) != BACKUP_DIR:
        raise ValueError(f"backup must be inside {BACKUP_DIR}")
    with open(full, encoding="utf-8") as fh:
        return json.load(fh)
