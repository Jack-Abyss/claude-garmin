# Commits, Versionen, Branches

## Conventional Commits
Format: `<type>(<scope>): <subject>`

| type | wann |
|---|---|
| `feat` | neues Tool, neuer Prompt, neue Funktion |
| `fix` | Fehler behoben |
| `refactor` | Umbau ohne Verhaltensänderung |
| `perf` | schneller, weniger Garmin-Aufrufe |
| `test` | Tests |
| `docs` | nur Doku |
| `build` | Abhängigkeiten, `manifest.json`, `.mcpb`, Installer |
| `ci` | GitHub Actions |
| `chore` | Sonstiges |

- `scope` aus den geänderten Pfaden: `server`, `login`, `chronik`, `installer`, `docs`, `release` …
- Subject: Englisch, Imperativ, kleingeschrieben, ohne Punkt, max. 72 Zeichen (`feat(server): add sleep details tool`).
- Body optional: *warum* statt *was*.
- Breaking Change (z. B. Tool umbenannt oder Parameter entfernt): `!` nach type/scope **und** Footer `BREAKING CHANGE: …`.
- Ein Commit = eine logische Änderung; Refactoring und Feature nie im selben Commit.

## Versionen (SemVer)
Die neue Version ergibt sich aus den Commits seit dem letzten Tag, der höchste Rang gewinnt:

| Commit | Erhöhung |
|---|---|
| `!` / `BREAKING CHANGE` | Major (1.4.2 → 2.0.0) |
| `feat` | Minor (1.4.2 → 1.5.0) |
| `fix`, `refactor`, `perf` | Patch (1.4.2 → 1.4.3) |
| `docs`, `test`, `build`, `ci`, `chore` | keine |

Version steht in `manifest.json` und `pyproject.toml`; `scripts/release.ps1` setzt beide und legt den Tag `vX.Y.Z` an.

## Branches
- `main` ist immer installierbar. Arbeit auf `feat/…`, `fix/…` oder `docs/…`, Zusammenführen per Pull Request.
- Nie `git push --force` auf `main`.
