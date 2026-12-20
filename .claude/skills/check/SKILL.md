---
name: check
description: Änderungen read-only gegen die Projektregeln prüfen
argument-hint: "[Fokus]"
---
Lass den Subagenten **reviewer** die aktuellen Änderungen prüfen (`git diff` und `git diff --staged`). Zusätzlicher Fokus: $ARGUMENTS

Gib sein Ergebnis unverändert nach Schwere sortiert wieder und ändere selbst keine Dateien.
