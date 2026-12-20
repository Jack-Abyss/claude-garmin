#!/usr/bin/env bash
# Installer für den Garmin-Connect-MCP-Connector in Claude Desktop (macOS).
#
# Doppelklick auf install.command im Projektordner startet dieses Skript.
# Es kann beliebig oft laufen; was schon erledigt ist, wird übersprungen.
#
# Schritte:
#   1. uv prüfen und bei Bedarf installieren (bringt Python selbst mit)
#   2. Claude Desktop prüfen
#   3. Python-Umgebung .venv anlegen (Python 3.12, über uv)
#   4. Pakete aus requirements.txt installieren
#   5. Garmin-E-Mail in .env speichern (das Passwort wird nie gespeichert)
#   6. Einmalige Garmin-Anmeldung (Tokens in ~/.garminconnect/)
#   7. Eintrag "garmin" in claude_desktop_config.json schreiben
#   8. Claude-Code-Befehle (/activities) nach ~/.claude/commands/ kopieren
#
# Optionen:
#   --reconfigure   E-Mail neu abfragen und neu bei Garmin anmelden
#   --skip-login    Garmin-Anmeldung überspringen
#
# Deinstallieren: uninstall.command (oder scripts/uninstall.sh)

set -euo pipefail

RECONFIGURE=0
SKIP_LOGIN=0
for arg in "$@"; do
    case "$arg" in
        --reconfigure) RECONFIGURE=1 ;;
        --skip-login)  SKIP_LOGIN=1 ;;
        -h|--help)     sed -n '2,21p' "$0"; exit 0 ;;
        *) echo "Unbekannte Option: $arg (erlaubt: --reconfigure, --skip-login)"; exit 2 ;;
    esac
done

# Das Skript liegt in scripts/, das Projekt (requirements.txt, .venv, .env) eine Ebene höher.
PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_DIR"

if [ -t 1 ]; then
    C_STEP=$'\033[36m'; C_OK=$'\033[32m'; C_WARN=$'\033[33m'; C_ERR=$'\033[31m'; C_DIM=$'\033[90m'; C_END=$'\033[0m'
else
    C_STEP=""; C_OK=""; C_WARN=""; C_ERR=""; C_DIM=""; C_END=""
fi
step() { printf '\n%s==> %s%s\n' "$C_STEP" "$1" "$C_END"; }
ok()   { printf '    %s[OK]%s  %s\n' "$C_OK" "$C_END" "$1"; }
info() { printf '    %s[..]  %s%s\n' "$C_DIM" "$1" "$C_END"; }
warn() { printf '    %s[!]%s   %s\n' "$C_WARN" "$C_END" "$1"; }
fail() { printf '    %s[FEHLER]%s %s\n' "$C_ERR" "$C_END" "$1"; exit 1; }

case "$(uname -s)" in
    Darwin) CLAUDE_DIR="$HOME/Library/Application Support/Claude" ;;
    *)      CLAUDE_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/Claude" ;;
esac
CLAUDE_CFG="$CLAUDE_DIR/claude_desktop_config.json"
VENV_PY="$PROJECT_DIR/.venv/bin/python"
TOKEN_DIR="$HOME/.garminconnect"

echo ""
echo "==================================================================="
echo "  claude-garmin – Installation für Claude Desktop (Mac)"
echo "==================================================================="
echo "  Projektordner: $PROJECT_DIR"

# ----------------------------------------------------------------------------
# 1. uv (verwaltet Python und Pakete, kein Homebrew nötig)
# ----------------------------------------------------------------------------
step "1/8  uv prüfen"
find_uv() {
    if command -v uv >/dev/null 2>&1; then command -v uv; return 0; fi
    for p in "$HOME/.local/bin/uv" "$HOME/.cargo/bin/uv" /opt/homebrew/bin/uv /usr/local/bin/uv; do
        if [ -x "$p" ]; then echo "$p"; return 0; fi
    done
    return 1
}
if UV="$(find_uv)"; then
    ok "uv gefunden: $UV"
else
    warn "uv fehlt. Ich installiere es jetzt mit dem offiziellen Skript von astral.sh (ca. 10 s)…"
    if ! curl -LsSf https://astral.sh/uv/install.sh | sh; then
        fail "uv konnte nicht installiert werden. Prüf die Internetverbindung und starte install.command erneut."
    fi
    UV="$(find_uv)" || fail "uv wurde installiert, aber nicht gefunden. Schließ das Terminal, öffne install.command erneut."
    ok "uv installiert: $UV"
fi

# ----------------------------------------------------------------------------
# 2. Claude Desktop
# ----------------------------------------------------------------------------
step "2/8  Claude Desktop prüfen"
if [ "$(uname -s)" = "Darwin" ]; then
    if [ -d "/Applications/Claude.app" ] || [ -d "$HOME/Applications/Claude.app" ]; then
        ok "Claude Desktop ist installiert"
    else
        warn "Claude Desktop nicht gefunden. Lade es von https://claude.ai/download,"
        warn "zieh es in den Ordner Programme, öffne es einmal und melde dich an."
        open "https://claude.ai/download" 2>/dev/null || true
        info "Die Installation läuft trotzdem weiter."
    fi
else
    info "Kein Mac: Prüfung übersprungen"
fi

# ----------------------------------------------------------------------------
# 3. Python-Umgebung
# ----------------------------------------------------------------------------
step "3/8  Python-Umgebung .venv"
if [ -x "$VENV_PY" ] && "$VENV_PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null; then
    ok ".venv gibt es schon ($("$VENV_PY" --version))"
else
    rm -rf "$PROJECT_DIR/.venv"
    info "Lege .venv mit Python 3.12 an (uv lädt Python beim ersten Mal herunter)…"
    "$UV" venv --quiet --python 3.12 "$PROJECT_DIR/.venv" || fail "Python-Umgebung konnte nicht angelegt werden."
    ok ".venv angelegt ($("$VENV_PY" --version))"
fi

# ----------------------------------------------------------------------------
# 4. Pakete
# ----------------------------------------------------------------------------
step "4/8  Pakete installieren (ca. 30 s)"
[ -f requirements.txt ] || fail "requirements.txt fehlt in $PROJECT_DIR"
if "$UV" pip install --quiet --python "$VENV_PY" -r requirements.txt; then
    ok "Pakete installiert"
else
    fail "Pakete konnten nicht installiert werden (siehe Meldung oben)."
fi

# ----------------------------------------------------------------------------
# 5. Garmin-E-Mail (.env)
# ----------------------------------------------------------------------------
step "5/8  Garmin-E-Mail (.env)"
if [ ! -f .env ] || [ "$RECONFIGURE" = 1 ]; then
    echo ""
    echo "    Gib die E-Mail deines Garmin-Connect-Kontos ein."
    echo "    Sie wird nur hier auf deinem Mac in der Datei .env gespeichert."
    while true; do
        read -r -p "    Garmin-E-Mail: " email
        email="$(printf '%s' "$email" | tr -d '[:space:]')"
        if [[ "$email" =~ ^[^@]+@[^@]+\.[^@]+$ ]]; then break; fi
        warn "Das sieht nicht nach einer E-Mail-Adresse aus. Bitte noch einmal."
    done
    printf 'GARMIN_EMAIL=%s\n' "$email" > .env
    chmod 600 .env
    ok ".env gespeichert (nur die E-Mail, kein Passwort)"
else
    ok ".env gibt es schon (neu eingeben: ./install.command --reconfigure)"
fi

# ----------------------------------------------------------------------------
# 6. Garmin-Anmeldung
# ----------------------------------------------------------------------------
step "6/8  Einmalige Garmin-Anmeldung"
if [ "$SKIP_LOGIN" = 1 ]; then
    warn "Anmeldung übersprungen (--skip-login)"
elif [ -f "$TOKEN_DIR/garmin_tokens.json" ] && [ "$RECONFIGURE" = 0 ]; then
    ok "Schon angemeldet, Tokens liegen in $TOKEN_DIR"
else
    if [ "$RECONFIGURE" = 1 ]; then
        rm -f "$TOKEN_DIR/garmin_tokens.json" "$TOKEN_DIR/oauth1_token.json" "$TOKEN_DIR/oauth2_token.json"
    fi
    echo ""
    echo "    Gleich fragt Garmin nach deinem Passwort. Beim Tippen siehst du"
    echo "    keine Zeichen, das ist normal. Das Passwort wird nicht gespeichert."
    echo "    Nutzt du einen Bestätigungscode (MFA), halte die App oder SMS bereit."
    echo ""
    if "$VENV_PY" garmin_mcp.py login && [ -f "$TOKEN_DIR/garmin_tokens.json" ]; then
        ok "Anmeldung erfolgreich"
    else
        fail "Anmeldung fehlgeschlagen. Prüf E-Mail und Passwort und starte im Terminal: ./install.command --reconfigure"
    fi
fi

# ----------------------------------------------------------------------------
# 7. Claude-Desktop-Konfiguration
# ----------------------------------------------------------------------------
step "7/8  Claude Desktop einrichten"
info "Datei: $CLAUDE_CFG"
mkdir -p "$CLAUDE_DIR"
# Zusammenführen statt überschreiben: andere Connectoren und Einstellungen bleiben erhalten.
"$VENV_PY" - "$CLAUDE_CFG" "$VENV_PY" "$PROJECT_DIR/garmin_mcp.py" <<'PY'
import json, os, shutil, sys
cfg_path, python, script = sys.argv[1:4]
cfg = {}
if os.path.exists(cfg_path):
    try:
        with open(cfg_path, encoding="utf-8") as f:
            cfg = json.load(f)
        if not isinstance(cfg, dict):
            raise ValueError("kein JSON-Objekt")
    except (ValueError, OSError):
        shutil.move(cfg_path, cfg_path + ".bak")
        print(f"    [!]   Alte Datei war kein gültiges JSON, gesichert als {cfg_path}.bak")
        cfg = {}
cfg.setdefault("mcpServers", {})["garmin"] = {"command": python, "args": [script]}
with open(cfg_path, "w", encoding="utf-8") as f:
    json.dump(cfg, f, indent=2, ensure_ascii=False)
    f.write("\n")
PY
ok "Eintrag \"garmin\" geschrieben"

# ----------------------------------------------------------------------------
# 8. Claude-Code-Befehle
# ----------------------------------------------------------------------------
step "8/8  Claude-Code-Befehle (/activities …)"
CMD_SRC="$PROJECT_DIR/.claude/commands"
CMD_DST="$HOME/.claude/commands"
if [ -d "$CMD_SRC" ]; then
    mkdir -p "$CMD_DST"
    for f in "$CMD_SRC"/*.md; do
        [ -e "$f" ] || continue
        name="$(basename "$f")"
        target="$CMD_DST/$name"
        if [ -f "$target" ]; then
            if cmp -s "$f" "$target"; then ok "/${name%.md} ist aktuell"; continue; fi
            cp "$target" "$target.bak"
            info "Vorhandenes /${name%.md} war anders, Sicherung: $name.bak"
        fi
        cp "$f" "$target"
        ok "/${name%.md} installiert"
    done
else
    info "Keine Befehle im Projekt, übersprungen"
fi

echo ""
echo "==================================================================="
echo "  ${C_OK}Fertig!${C_END}"
echo "==================================================================="
echo ""
echo "So geht es weiter:"
echo "  1. Claude Desktop ganz beenden (⌘Q) und neu öffnen."
echo '  2. Neuen Chat öffnen und fragen: „Wie gut bin ich heute erholt?“'
echo "  3. Fertige Befehle: im Chatfeld auf + → garmin klicken."
echo ""
echo "Neu anmelden oder andere E-Mail:  im Terminal ./install.command --reconfigure"
echo "Entfernen:                         Doppelklick auf uninstall.command"
echo ""
