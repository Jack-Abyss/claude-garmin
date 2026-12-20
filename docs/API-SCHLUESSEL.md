# Optional: Anmeldung mit dem persönlichen Garmin-API-Schlüssel

Normalerweise meldest du dich mit E-Mail und Passwort an (*„Verbinde mich mit Garmin“*). Das liefert **alle** Daten und bleibt der empfohlene Weg.

Zusätzlich kannst du Garmins offiziellen **persönlichen API-Schlüssel** hinterlegen. Er ist praktisch, wenn

- dein Garmin-Konto kein Passwort hat (Anmeldung nur über Google oder Apple),
- die normale Anmeldung gerade nicht klappt, z. B. weil Garmin sie geändert hat,
- du dein Passwort gar nicht verwenden willst.

## Was der Schlüssel kann und was nicht

| Mit API-Schlüssel verfügbar | Nur mit normaler Anmeldung |
|---|---|
| Aktivitäten und Aktivitätsliste | Trainingsbereitschaft und Trainingszustand |
| Schlaf, HRV, Body Battery | VO2max und Wettkampfprognosen |
| Stress, Ruhepuls | persönliche Rekorde, Ausrüstung |
| Belastung der letzten Wochen (aus den Aktivitäten) | Endurance Score, Laktatschwelle, Lauftoleranz |
| | Ziele, Workouts, Trainingskalender, Trainingspläne |

Der Schlüssel kann nur **lesen**, nur **dein eigenes** Konto und läuft nach spätestens **einem Jahr** ab. Er ist laut Garmin nur für die private, nicht kommerzielle Nutzung gedacht.

## So richtest du ihn ein

1. In **Garmin Connect im Browser** auf **Einstellungen → Persönlicher API-Schlüssel** gehen und einen Schlüssel erstellen. Garmin zeigt ihn **nur einmal** an: sofort kopieren.
2. In **Claude Desktop** auf **Einstellungen → Erweiterungen → Garmin Connect → Konfigurieren** gehen und den Schlüssel in das Feld **Garmin personal API key** einfügen. Claude Desktop speichert ihn im Schlüsselbund deines Systems.
   *Mit Skript-Installation:* stattdessen in die Datei `.env` im Projektordner `GARMIN_API_KEY=dein-schlüssel` schreiben.
3. Claude Desktop ganz beenden und neu öffnen, dann im Chat fragen: *„Ist Garmin verbunden?“*

> 🔒 Den Schlüssel **nie in den Chat** schreiben, nie teilen und nie ins Repository einchecken. Er ist so geheim wie ein Passwort. Wer ihn hat, kann deine Gesundheitsdaten lesen. Wenn er nach außen gelangt ist: in Garmin Connect löschen und neu erstellen.

## Welche Anmeldung wird genutzt?

Standard ist `GARMIN_AUTH=auto`: Hast du dich normal angemeldet, nutzt der Server diese Anmeldung mit allen Daten. Fehlt sie oder ist sie abgelaufen, springt automatisch der API-Schlüssel ein. Claude sagt dir dann, welche Werte fehlen, statt sie zu raten.

Wer nur den Schlüssel nutzen will, setzt in den Einstellungen der Erweiterung den Haken **Use only the personal API key** (bei Skript-Installation: `GARMIN_AUTH=api_key` in der `.env`). Mit `GARMIN_AUTH=login` in der `.env` wird der Schlüssel nie verwendet.

## Wenn es nicht klappt

| Problem | Lösung |
|---|---|
| „Personal API key sign-in failed“ | Der Schlüssel ist falsch, gelöscht oder abgelaufen. In Garmin Connect löschen, neu erstellen und neu eintragen. |
| Viele Felder sind leer | Das sind Werte, die Garmin über den Schlüssel nicht herausgibt (siehe Tabelle). Für sie normal anmelden. |
| Läuft der Schlüssel bald ab? | Garmin zeigt das Ablaufdatum unter *Persönlicher API-Schlüssel*. Rechtzeitig einen neuen erstellen. |

Quelle: [Garmin Developer: Personal API](https://developer.garmin.com/gc-developer-program/personal/personal-api/) und [FAQ](https://developer.garmin.com/gc-developer-program/personal/personal-faq/).
