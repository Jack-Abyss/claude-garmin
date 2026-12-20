---
name: doku
description: Doku an die aktuellen Änderungen anpassen (Einsteiger, Windows und Mac)
argument-hint: "[Datei oder Thema]"
---
Gleiche die Doku mit den aktuellen Änderungen ab (`git diff main...HEAD` und ungespeicherte Änderungen). Fokus: $ARGUMENTS

1. Liste auf, welche Stellen veraltet sind: README (Tabellen „Was liegt wo?“ und „Dokumentation“, Anzahl Tools), `docs/SCHNELLSTART.md`, `docs/INSTALLATION.md`, `docs/TOOLS.md`, `docs/FEHLERHILFE.md`, `chronik/README.md`, `CHANGELOG.md`.
2. Passe sie nach `.claude/rules/doku.md` an: Einsteiger-Sprache, Windows und Mac nebeneinander, keine echten Daten.
3. Zeig am Ende kurz, was du geändert hast, und schlag eine Commit-Message vor (`docs(…): …`).
