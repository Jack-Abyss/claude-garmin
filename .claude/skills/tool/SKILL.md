---
name: tool
description: Neues Garmin-Tool nach dem Projektmuster anlegen (mit Plan und Doku)
argument-hint: "<name> <was es liefern soll>"
---
Lege ein neues MCP-Tool an: $ARGUMENTS

1. **Plan zuerst:** Lies `.claude/rules/python-server.md` und ein ähnliches bestehendes Tool in `garmin_mcp.py`. Nenne Name (`get_…`), Parameter mit Standardwerten, die `garminconnect`-Methoden, die du nutzen willst, und die Rückgabe-Schlüssel. Warte auf mein OK.
2. **Umsetzen:** Funktion mit `@mcp.tool()` neben verwandten Tools, Docstring mit `Returns:` und „Call this when …“, Aufrufe über `_get_client()` und `_safe(...)`.
3. **Prüfen:** `python -m py_compile garmin_mcp.py`. Einen Aufruf in `tests/test_tools.py` ergänzen, aber **nicht** selbst ausführen (braucht echtes Garmin-Login), sondern mir den Befehl nennen.
4. **Doku:** Zeile in `docs/TOOLS.md`, Anzahl der Tools in README und `docs/SCHNELLSTART.md` anpassen, falls genannt, Eintrag im CHANGELOG unter „Unveröffentlicht“ → „Neu“.
5. Commit-Message nach `.claude/rules/commits.md` vorschlagen (`feat(server): …`), nicht selbst committen.
