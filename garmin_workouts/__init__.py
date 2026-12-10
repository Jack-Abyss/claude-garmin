"""Structured-workout logic for the Garmin MCP server (no network).

* ``spec``: Garmin type tables, units and parsers
* ``tree``: step paths ("3", "3.2") over the step tree
* ``build``: compact step spec -> Garmin workout JSON
* ``edit``: in-place edit operations
* ``check``: inspection and watch-behaviour warnings
* ``convert``: export to the step spec, field-by-field diff
* ``intervals``: rep / set / median / fade analysis of recorded laps
"""
