# Schnellstart: Garmin + Claude (für Einsteiger)

Mit dieser Erweiterung kannst du mit Claude über deine **echten Garmin-Daten** sprechen: Erholung, Training, Aktivitäten, Fitness und Trainingspläne.

Sie funktioniert auf **Windows** und auf dem **Mac**. Du brauchst kein Terminal, kein Python und keine Konfigurationsdateien.

**Was es kostet:** nichts. Die Erweiterung ist frei (MIT-Lizenz), braucht keinen API-Schlüssel und kein Abo. Du brauchst nur ein Garmin-Connect-Konto und ein Claude-Konto. Claude selbst hat je nach Tarif eigene Nutzungsgrenzen.

---

## In 5 Schritten startklar

1. **Claude Desktop installieren** von [claude.ai/download](https://claude.ai/download) und anmelden.
   *Mac:* die geladene Datei öffnen und **Claude** in den Ordner **Programme** ziehen.
2. **[garmin.mcpb herunterladen](https://github.com/VZurvan/claude-garmin/releases/latest/download/garmin.mcpb)** (ein Klick, die Datei landet in deinem Download-Ordner).
3. **Doppelklick auf `garmin.mcpb`** → in Claude Desktop auf **Installieren** klicken.
   Die Felder *E-Mail* und *Sprache* sind optional. Trag bei Sprache z. B. `Deutsch` ein.
   Klappt der Doppelklick nicht, öffne in Claude Desktop **Einstellungen → Erweiterungen** und zieh die Datei in das Fenster.
4. **Neuen Chat öffnen** und schreiben: *„Verbinde mich mit Garmin“*.
   Im Browser öffnet sich eine Anmeldeseite. Gib dort deine Garmin-E-Mail, dein Passwort und, falls du ihn nutzt, den Bestätigungscode (MFA) ein.
5. **Fertig!** Klick im Chatfeld auf **+ → garmin** und wähl einen fertigen Befehl aus.

> 🔒 **Dein Passwort** gibst du nur auf der Anmeldeseite im Browser ein, **niemals im Chat**. Es geht direkt an Garmin und wird nirgends gespeichert. Claude speichert nur einen Anmelde-Schlüssel (Token) auf deinem Computer, und der hält mehrere Monate.

> 🔑 **Kein Passwort oder Probleme mit der Anmeldung?** Du kannst zusätzlich Garmins persönlichen API-Schlüssel hinterlegen. Er liefert nur einen Teil der Daten (Aktivitäten, Schlaf, HRV, Body Battery, Stress). Anleitung: [API-SCHLUESSEL.md](API-SCHLUESSEL.md).

> ⏳ Der **erste Start** kann etwa eine Minute dauern, weil Claude Desktop Python und die nötigen Pakete einmalig herunterlädt. Meldet Claude Desktop, dass `uv` fehlt, installier es einmal und starte Claude Desktop danach neu:
> - **Windows:** in PowerShell `winget install astral-sh.uv`
> - **Mac:** im Programm *Terminal* (⌘ + Leertaste, „Terminal“ tippen) `curl -LsSf https://astral.sh/uv/install.sh | sh`
>
> Oder einfacher: einmal das Installationsskript unten ausführen, es richtet `uv` mit ein.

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

## Alternative: Installation mit Skript

Falls die Erweiterung bei dir nicht startet, gibt es ein Skript, das alles einrichtet. Lade dazu das Projekt als ZIP ([direkter Download](https://github.com/VZurvan/claude-garmin/archive/refs/heads/main.zip)) und entpacke es, z. B. in deinen Dokumente-Ordner. Nutze nur einen der beiden Wege, sonst taucht Garmin in Claude doppelt auf.

**Windows:** Doppelklick auf `install.bat`.

**Mac:**
1. Doppelklick auf `install.command`. Es öffnet sich ein Terminal-Fenster.
2. Meldet der Mac *„kann nicht geöffnet werden, da es von einem nicht verifizierten Entwickler stammt“*: Rechtsklick auf `install.command` → **Öffnen** → **Öffnen**. Ab macOS 15 geht das so: **Systemeinstellungen → Datenschutz & Sicherheit**, ganz unten bei `install.command` auf **Dennoch öffnen** klicken.
3. Das Skript fragt nach deiner Garmin-E-Mail und dann nach dem Passwort. Beim Tippen des Passworts siehst du keine Zeichen, das ist normal. Gespeichert wird nur die E-Mail.
4. Am Ende Claude Desktop mit **⌘Q** ganz beenden und neu öffnen.

Entfernen geht genauso mit `uninstall.bat` (Windows) bzw. `uninstall.command` (Mac).

---

## Hilfe bei Problemen

| Problem | Lösung |
|---|---|
| Claude sagt, du bist nicht angemeldet | Schreib *„Melde mich erneut bei Garmin an“*. Die Anmeldeseite öffnet sich wieder. |
| Es öffnet sich kein Browserfenster | Claude zeigt dir einen Link (`http://127.0.0.1:…`). Klick ihn an. |
| „Zu viele Anmeldeversuche“ | Garmin bremst zu viele Anmeldungen kurz aus. Warte 10–15 Minuten. |
| Viele Werte fehlen (z. B. HRV, Training Readiness) | Ältere Uhren messen diese Werte nicht. Das ist kein Fehler. |
| Die Erweiterung startet nicht | Beende Claude Desktop ganz: unter **Windows** auch über das Symbol unten rechts in der Taskleiste, auf dem **Mac** mit **⌘Q**. Öffne es neu und prüf unter *Einstellungen → Erweiterungen*, ob „Garmin Connect“ aktiv ist. |
| Mac: `install.command` lässt sich nicht öffnen | Siehe Schritt 2 im Abschnitt *Alternative: Installation mit Skript*. |

Mehr Details stehen in der [Installationsanleitung](INSTALLATION.md) und der [Fehlerhilfe](FEHLERHILFE.md) (beide Englisch).
