"""Workout authoring, calendar and activity-analysis tools for the Garmin MCP server.

``garmin_mcp.py`` calls ``register(mcp, get_client)``. Layout:

* network-free workout logic: ``spec`` (Garmin type tables, units, parsers),
  ``tree`` (step paths), ``build`` (step spec -> Garmin JSON), ``edit``
  (in-place operations), ``check`` (inspection and watch warnings),
  ``convert`` (export to spec, field-by-field diff), ``intervals`` (lap
  analysis);
* shared I/O: ``catalog`` (valid exercise names), ``backups``, ``remote``;
* MCP tools: ``tools_workouts``, ``tools_calendar``, ``tools_activities``.

Every write tool backs up the current Garmin object first
(``GARMIN_MCP_BACKUP_DIR``, default ``~/.garminconnect/backups``), supports a
preview where that makes sense (``dry_run``), and reads the result back.
``GARMIN_MCP_READ_ONLY=1`` registers only the read tools.
"""
from __future__ import annotations

import inspect
from typing import Any, Callable

from . import tools_activities, tools_calendar, tools_workouts
from .remote import read_only


def register(mcp: Any, get_client: Callable[[], Any]) -> None:
    """Attach the tools to a FastMCP server."""
    try:
        from mcp.types import ToolAnnotations
    except ImportError:  # older mcp without annotations
        ToolAnnotations = None  # type: ignore[assignment,misc]
    supports_annotations = ToolAnnotations is not None and "annotations" in inspect.signature(mcp.tool).parameters

    def tool(read: bool, destructive: bool = False, idempotent: bool | None = None) -> Callable:
        kwargs: dict[str, Any] = {}
        if supports_annotations:
            kwargs["annotations"] = ToolAnnotations(
                readOnlyHint=read, destructiveHint=destructive,
                idempotentHint=read if idempotent is None else idempotent, openWorldHint=True)

        def deco(fn: Callable) -> Callable:
            if not read and read_only():
                return fn
            return mcp.tool(**kwargs)(fn)
        return deco

    for module in (tools_workouts, tools_calendar, tools_activities):
        module.register(tool, get_client)
