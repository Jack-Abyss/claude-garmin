# Trainingschronik

Ein Trainingstagebuch als einzelne HTML-Datei (`index.html`) für Laufen, Trail, Skitour, Rad und Kraft. Gedacht als Artefakt in Claude Desktop, läuft aber auch in jedem Browser.

## Was sie kann

- Einheiten von Hand eintragen, per GPX/TCX-Datei laden oder aus Garmin übernehmen
- Wochenumfänge (km, Höhenmeter, Stunden) und Fortschritt zu zwei Wettkampfzielen
- Wettkampfplan über 24 Wochen mit Soll und Ist pro Woche, inklusive Kraft-Zähler
- Bergtempo (Höhenmeter pro Stunde), 80/20-Zonenanteil nach Ø-HF, Jahresbilanz
- „Chronik-Update“ einer Einheit als Text kopieren, ganze Liste als CSV

## Wie sie an Garmin kommt

In Claude Desktop ruft die App den Garmin-Connector aus diesem Repo auf (`window.claude.use('mcp')`, Server `host:garmin`), etwa `get_activities`, `get_hill_score` und `get_endurance_score`. Dafür muss der Connector installiert und angemeldet sein, siehe [Schnellstart](../docs/SCHNELLSTART.md).

## Wo die Daten liegen

Nicht in dieser Datei und nicht im Repo. Als Claude-Artefakt speichert die App Einheiten und Einstellungen im Artefakt-Speicher deines Kontos, im normalen Browser im `localStorage`. Der Code enthält keine Trainingsdaten.

## Starten

- **In Claude Desktop:** Claude bitten, `chronik/index.html` als Artefakt zu veröffentlichen, und es dort öffnen. Nur so klappt der Garmin-Abgleich.
- **Im Browser:** `index.html` doppelklicken. Eintragen, GPX-Import und alle Auswertungen funktionieren, der Garmin-Abgleich nicht.

## Eigene Ziele und eigenen Plan eintragen

Ganz oben im `<script>`-Teil steht ein Block **Konfiguration** mit Beispielwerten:

| Wert | Bedeutung |
|---|---|
| `GOAL1`, `GOAL2` | Name, Distanz (km), Höhenmeter und geschätzte Stunden von Haupt- und Nebenziel |
| `HFMAX_DEFAULT` | maximale Herzfrequenz für die Zonen |
| `KRAFT_DEFAULT` | Ziel an Krafteinheiten pro Woche |
| `PLAN_START` | Montag der ersten Planwoche |
| `PLAN` | 24 Wochen als `[Phase, Stunden, Höhenmeter, Schlüsseleinheit]`, Wochen 17 bis 20 sind der Spitzenblock |

Wettkampftermine, HFmax und Kraft-Ziel lassen sich auch in der App unter **Einstellungen** ändern. Diese Werte werden mit deinen Daten gespeichert, nicht im Code.
