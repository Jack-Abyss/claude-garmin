# CLAUDE.md

Projektkontext für Claude Code. Kurz halten: Details stehen in `.claude/rules/`, Entwickler-Befehle (`/check`, `/tool`, `/release`, `/doku`) in `.claude/skills/`. `.claude/commands/` enthält nur `/activities`, das die Installer zu den Nutzern kopieren.

## Projekt
Ein lokaler MCP-Server (`garmin_mcp.py`), der Garmin-Connect-Daten (Erholung, Fitness, Belastung, Aktivitäten, Pläne) in Claude Desktop bringt, dazu die Trainingschronik (`chronik/index.html`) als Web-App. Zielgruppe sind Sportlerinnen und Sportler ohne Programmierkenntnisse, auf Windows und macOS.

## Technik
- **Server:** Python 3.11+, [`mcp`](https://github.com/modelcontextprotocol/python-sdk) (FastMCP, stdio), [`garminconnect`](https://github.com/cyberjunky/python-garminconnect) ≥ 0.3, `curl_cffi`, `python-dotenv`
- **Anmeldung:** lokale Browserseite (Tool `garmin_login`), Tokens in `~/.garminconnect`. Optional Garmins persönlicher API-Schlüssel (`garmin_personal_api.py`, nur Lesen, Teil der Tools, siehe `docs/API-SCHLUESSEL.md`). **Kein `garth`** (eingestellt, garminconnect ≥ 0.3 braucht es nicht).
- **Verteilung:** `.mcpb`-Paket (`manifest.json`), Doppelklick-Installer (`install.bat`, `install.command`), Skripte in `scripts/`
- **Release:** Git-Tag `vX.Y.Z` → GitHub Action `.github/workflows/release.yml` baut `garmin.mcpb`

## Befehle
| Zweck | Befehl |
|---|---|
| Abhängigkeiten | `pip install -r requirements.txt` |
| Syntax-Check | `python -m py_compile garmin_mcp.py` |
| Unit-Tests (ohne Netz) | `python -m unittest discover -s tests -p "test_*guard*.py"` · `python -m pytest tests/test_personal_api.py` |
| Rauchtest gegen echtes Garmin-Konto | `python tests/test_tools.py [name]` (braucht Login, nur lokal, nie in CI erzwingen) |
| `.mcpb` bauen (Windows) | `.\scripts\build_mcpb.ps1` |
| Release vorbereiten | `.\scripts\release.ps1 -Version X.Y.Z [-Push]` → besser `/release` |

## Goldene Regeln
1. **Keine Geheimnisse und keine Trainingsdaten ins Repo**: keine Passwörter, Tokens, API-Schlüssel, E-Mail-Adressen, echten Aktivitäten oder persönlichen Ziele. Die Chronik im Repo enthält nur neutrale Beispielziele und einen Musterplan. `.claude/hooks/secret_guard.py` blockiert offensichtliche Fälle.
2. **Einsteiger zuerst**: Installation ohne Terminal muss weiter funktionieren; jede Änderung, die Nutzer betrifft, steht verständlich in der Doku.
3. **Windows und Mac gleich behandeln**: neue Skripte, Pfade und Doku-Schritte immer für beide.
4. **garminconnect bleibt der Datenweg**; Garmin-Aufrufe über `_safe(...)` kapseln, damit ein fehlender Wert nicht das ganze Tool abbricht.
5. **Conventional Commits**, Versionen nach SemVer, Änderungen im [CHANGELOG](CHANGELOG.md).
6. Keine neuen Abhängigkeiten und keine Änderung an Tool-Namen oder -Parametern ohne Rückfrage (Claude-Desktop-Nutzer verlassen sich darauf).
7. Unklar? Nachfragen statt raten.

## Persönlich
Eigene Ergänzungen in `CLAUDE.local.md` (steht in `.gitignore`), Claude Code lädt sie automatisch mit.
