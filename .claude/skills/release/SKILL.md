---
name: release
description: Neue Version bestimmen, CHANGELOG pflegen und Release vorbereiten
argument-hint: "[Version]"
disable-model-invocation: true
---
Bereite ein Release vor. Gewünschte Version (optional): $ARGUMENTS

1. Letzten Tag finden (`git describe --tags --abbrev=0`) und die Commits seitdem lesen (`git log <tag>..HEAD --oneline`).
2. Ohne angegebene Version die neue Version nach `.claude/rules/commits.md` (SemVer-Tabelle) bestimmen und begründen. Nur `docs`/`test`/`ci`/`chore` → sagen, dass kein Release nötig ist, und aufhören.
3. Im `CHANGELOG.md` den Block „Unveröffentlicht“ in `## [X.Y.Z] – JJJJ-MM-TT` umbenennen, fehlende Punkte aus den Commits ergänzen (verständlich für Nutzer, Deutsch), neuen leeren Block „Unveröffentlicht“ darüber anlegen.
4. `python -m py_compile garmin_mcp.py garmin_personal_api.py`, `python -m unittest discover -s tests -p "test_*guard*.py"` und `python -m pytest tests/test_personal_api.py` ausführen; bei Fehlern abbrechen.
5. Den CHANGELOG committen (`docs(release): changelog for vX.Y.Z`), dann mir den Befehl `.\scripts\release.ps1 -Version X.Y.Z -Push` nennen. **Nicht selbst taggen oder pushen.**
