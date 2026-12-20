# Schnellstart: Garmin + Claude (für Einsteiger)

Mit dieser Erweiterung kannst du mit Claude über deine **echten Garmin-Daten** sprechen: Erholung, Training, Aktivitäten, Fitness und Trainingspläne.

Du brauchst kein PowerShell, kein Python und keine Konfigurationsdateien.

---

## In 5 Schritten startklar

1. **Claude Desktop installieren** von [claude.ai/download](https://claude.ai/download) und anmelden.
2. **`garmin.mcpb` herunterladen** von der Seite [Releases](https://github.com/VZurvan/claude-garmin/releases).
3. **Doppelklick auf `garmin.mcpb`** → in Claude Desktop auf **Installieren** klicken.
   Die Felder *E-Mail* und *Sprache* sind optional. Trag bei Sprache z. B. `Deutsch` ein.
4. **Neuen Chat öffnen** und schreiben: *„Verbinde mich mit Garmin“*.
   Im Browser öffnet sich eine Anmeldeseite. Gib dort deine Garmin-E-Mail, dein Passwort und, falls du ihn nutzt, den Bestätigungscode (MFA) ein.
5. **Fertig!** Klick im Chatfeld auf **+ → garmin** und wähl einen fertigen Befehl aus.

> 🔒 **Dein Passwort** gibst du nur auf der Anmeldeseite im Browser ein, **niemals im Chat**. Es geht direkt an Garmin und wird nirgends gespeichert. Claude speichert nur einen Anmelde-Schlüssel (Token) auf deinem PC, und der hält mehrere Monate.

> ⏳ Der **erste Start** kann etwa eine Minute dauern, weil Claude Desktop Python und die nötigen Pakete einmalig herunterlädt. Meldet Claude Desktop, dass `uv` fehlt, dann führ einmal in PowerShell `winget install astral-sh.uv` aus und starte Claude Desktop neu.

---

## Fertige Befehle (Chatfeld → **+** → **garmin**)

| Befehl | Was er macht |
|---|---|
| **Erste Schritte** | prüft die Verbindung, meldet dich bei Bedarf an und zeigt Beispielfragen |
| **Erholung heute** | sagt, ob du heute hart, locker oder gar nicht trainieren solltest |
| **Wochenrückblick** | zeigt die letzten 7 Tage als Tabelle und gibt einen Tipp für nächste Woche |
| **Aktivitäten seit Datum** | listet alle Einheiten ab einem Datum auf, z. B. `1.12.2025` |
| **Letzte Aktivität analysieren** | wertet dein letztes Training genau aus |
| **Trainingsplan** | erstellt einen Wochenplan für dein Ziel, passend zu deiner Form |

## Beispielfragen

- *„Wie gut bin ich heute erholt?“*
- *„Fass meine letzten 2 Wochen Training zusammen.“*
- *„Wie hat sich meine VO2max in den letzten 3 Monaten entwickelt?“*
- *„Erstell mir einen 8-Wochen-Plan für einen 10-km-Lauf unter 50 Minuten.“*

**Tipp:** Schreib „meine Daten“ oder „laut Garmin“ in deine Frage. Dann holt Claude sicher deine echten Werte, statt allgemeine Tipps zu geben.

---

## Hilfe bei Problemen

| Problem | Lösung |
|---|---|
| Claude sagt, du bist nicht angemeldet | Schreib *„Melde mich erneut bei Garmin an“*. Die Anmeldeseite öffnet sich wieder. |
| Es öffnet sich kein Browserfenster | Claude zeigt dir einen Link (`http://127.0.0.1:…`). Klick ihn an. |
| „Zu viele Anmeldeversuche“ | Garmin bremst zu viele Anmeldungen kurz aus. Warte 10–15 Minuten. |
| Viele Werte fehlen (z. B. HRV, Training Readiness) | Ältere Uhren messen diese Werte nicht. Das ist kein Fehler. |
| Die Erweiterung startet nicht | Starte Claude Desktop ganz neu, auch über das Symbol unten rechts in der Taskleiste. Prüf dann unter *Einstellungen → Erweiterungen*, ob „Garmin Connect“ aktiv ist. |

Lieber die klassische Installation mit Skript? Die steht in der [Installationsanleitung](INSTALLATION.md#quick-install-automated-script) (Englisch).
