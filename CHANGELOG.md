# Changelog

Alle wichtigen Änderungen an claude-garmin. Format nach [Keep a Changelog](https://keepachangelog.com/de/1.1.0/), Versionen nach [SemVer](https://semver.org/lang/de/). Releases erscheinen als Git-Tag `vX.Y.Z` mit `garmin.mcpb` unter [Releases](https://github.com/VZurvan/claude-garmin/releases).

## [Unveröffentlicht]

### Neu
- Optionale Anmeldung mit Garmins persönlichem API-Schlüssel (`garmin_personal_api.py`, nur Lesen, deckt einen Teil der Tools ab), Anleitung in `docs/API-SCHLUESSEL.md`.
- KI-Anweisungen für Claude Code nach dem Vorbild von Kilo-Starter: `CLAUDE.md`, Regeln in `.claude/rules/`, Skills `/check`, `/tool`, `/release`, `/doku`, Subagent `reviewer`, Berechtigungen in `.claude/settings.json`.
- Secret-Guard (`.claude/hooks/secret_guard.py`): blockiert Passwörter, Tokens und Schlüssel in Repo-Dateien, mit Unit-Tests ohne Netz (`tests/test_secret_guard.py`).
- Trainingschronik (`chronik/`): Web-App als Trainingstagebuch mit Beispielzielen und Musterplan.
- Installer und Deinstaller für macOS (`install.command`, `uninstall.command`, `scripts/install.sh`), Einsteiger-Anleitung für Windows und Mac.
- Eigene Sportarten Skitour (Skitour, Splitboard) und Wandern/Bergsteigen; `get_recent_load` zählt sie mit Höhenmetern.

### Behoben
- API-Schlüssel-Modus: Aktivitäten in 100er-Blöcken, Body-Battery-Werte, Stress ohne Messung; Haken „Use only the personal API key“ und `garmin_status(diagnose=True)`.

### Geändert
- Repo neu geordnet: `docs/`, `scripts/`, `tests/`, kurze README.
- `garminconnect` ≥ 0.3 vorausgesetzt, keine Abhängigkeit von `garth` mehr.

## [1.1.0] – 2026-11-29

### Neu
- Slash-Befehl `/activities` für Claude Code, vom Installer nach `~/.claude/commands` kopiert.
- Release-Workflow (GitHub Action) und `scripts/release.ps1`.
- Einsteigerfreundliche Anmeldung über eine lokale Browserseite und fertige Prompts.
- Garmin-Passwort optional, sobald Tokens gespeichert sind.
- Höhenmeter und Training Effect in den Aktivitäten.

### Behoben
- Token-Cache wird erneuert, wenn die Anmeldung fehlschlägt.

## [0.3.0] – 2026-05-19

### Neu
- Sechs weitere Tools: Kraft, Schwimmen, Rad, Achtsamkeit, Intervalle und Komplett-Snapshot.

## [0.2.0] – 2026-05-14

### Neu
- Von 8 auf 20 Tools erweitert, breite Abdeckung der Garmin-Daten.

## [0.1.0] – 2026-05-12

### Neu
- Erste Version: MCP-Server für Claude Desktop mit Garmin-Connect-Anbindung.
