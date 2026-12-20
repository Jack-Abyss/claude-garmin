# claude-garmin

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![Platform: Windows](https://img.shields.io/badge/platform-Windows-lightgrey.svg)](#)
[![MCP](https://img.shields.io/badge/MCP-compatible-purple.svg)](https://modelcontextprotocol.io/)

Deine Garmin-Daten in Claude, plus eine Trainingschronik, die daraus lebt.

- **Garmin-MCP-Server** (`garmin_mcp.py`): ein Connector für Claude Desktop. Claude liest damit Erholung, Fitness, Belastung, Aktivitäten und Trainingspläne direkt aus Garmin Connect, 28 Tools und 6 fertige Prompts.
- **Trainingschronik** (`chronik/`): eine Web-App als Trainingstagebuch für Laufen, Trail, Skitour, Rad und Kraft. Sie holt Aktivitäten über den Garmin-Connector, zeigt Wochenumfänge, einen Wettkampfplan mit Soll und Ist, Bergtempo, Zonen und Jahresbilanz.

## So hängt es zusammen

```
Garmin-Uhr ─► Garmin Connect ─► garmin_mcp.py ─► Claude Desktop ─► du im Chat
                                     │
                                     └──────────► Trainingschronik (chronik/index.html)
```

Der Server läuft nur lokal auf deinem PC, solange Claude Desktop offen ist. Dein Garmin-Passwort gibst du nur auf einer lokalen Anmeldeseite ein, nie im Chat.

## Schnellstart

1. [Claude Desktop](https://claude.ai/download) installieren und anmelden.
2. `garmin.mcpb` von den [Releases](https://github.com/VZurvan/claude-garmin/releases) laden und doppelklicken.
3. Im Chat schreiben: *„Verbinde mich mit Garmin“*. Danach im Chatfeld **+ → garmin** einen fertigen Prompt wählen.

Ausführlich auf Deutsch: [docs/SCHNELLSTART.md](docs/SCHNELLSTART.md). Alternative mit Skript: `install.bat` doppelklicken, Details in [docs/INSTALLATION.md](docs/INSTALLATION.md).

Die Trainingschronik einrichten: [chronik/README.md](chronik/README.md).

## Was liegt wo?

| Pfad | Inhalt |
|---|---|
| `garmin_mcp.py` | der MCP-Server (alle Tools und Prompts) |
| `manifest.json`, `pyproject.toml`, `requirements.txt` | Paket-Infos und Abhängigkeiten, auch für das `.mcpb`-Paket |
| `install.bat`, `uninstall.bat` | Doppelklick-Installer und -Deinstaller für Windows |
| `chronik/` | Trainingschronik-App (`index.html`) und ihre Anleitung |
| `docs/` | Anleitungen: Schnellstart, Installation, Tools, Fehlerhilfe, Entwicklung |
| `scripts/` | PowerShell-Skripte: Installation, Deinstallation, `.mcpb` bauen, Release |
| `tests/` | `test_tools.py`: Rauchtest gegen dein echtes Garmin-Konto |
| `.claude/commands/` | Slash-Befehl `/activities` für Claude Code |
| `.github/workflows/` | baut bei einem Versions-Tag das Release |

## Dokumentation

| Datei | Wofür |
|---|---|
| [docs/SCHNELLSTART.md](docs/SCHNELLSTART.md) | Einstieg in 5 Schritten (Deutsch) |
| [docs/INSTALLATION.md](docs/INSTALLATION.md) | Erweiterung, Skript oder manuelle Installation, erneut anmelden (Englisch) |
| [docs/TOOLS.md](docs/TOOLS.md) | alle Tools und Prompts, Tipps für gute Fragen (Englisch) |
| [docs/FEHLERHILFE.md](docs/FEHLERHILFE.md) | Probleme lösen, aktualisieren, deinstallieren (Englisch) |
| [docs/ENTWICKLUNG.md](docs/ENTWICKLUNG.md) | Technik, Releases, Mitmachen (Englisch) |
| [chronik/README.md](chronik/README.md) | Trainingschronik: Funktionen, Ziele und Plan anpassen |

## Lizenz und Dank

[MIT](LICENSE). Danke an [cyberjunky/python-garminconnect](https://github.com/cyberjunky/python-garminconnect), [matin/garth](https://github.com/matin/garth) und [Anthropic](https://www.anthropic.com/) für Claude Desktop und MCP.
