#!/usr/bin/env bash
# Deinstaller für den Garmin-Connect-MCP-Connector (macOS).
#
# Doppelklick auf uninstall.command im Projektordner startet dieses Skript.
#
# Entfernt:
#   - den Eintrag "garmin" aus claude_desktop_config.json
#   - die Garmin-Tokens in ~/.garminconnect/
#   - die Python-Umgebung .venv
#   - die Datei .env (Garmin-E-Mail)
#   - die Claude-Code-Befehle (/activities) in ~/.claude/commands/, nur unveränderte Kopien
#
# Bleibt erhalten: uv, Claude Desktop, die Projektdateien und eine per
# Doppelklick installierte Erweiterung garmin.mcpb (die entfernst du in
# Claude Desktop unter Einstellungen → Erweiterungen).
#
# Optionen:
#   --keep-tokens    Garmin-Tokens behalten
#   --keep-env       .env behalten
#   --keep-venv      .venv behalten
#   --keep-commands  /activities behalten
#   --force          nicht nachfragen

set -uo pipefail

KEEP_TOKENS=0; KEEP_ENV=0; KEEP_VENV=0; KEEP_COMMANDS=0; FORCE=0
for arg in "$@"; do
    case "$arg" in
        --keep-tokens)   KEEP_TOKENS=1 ;;
        --keep-env)      KEEP_ENV=1 ;;
        --keep-venv)     KEEP_VENV=1 ;;
        --keep-commands) KEEP_COMMANDS=1 ;;
        --force)         FORCE=1 ;;
        -h|--help)       sed -n '2,23p' "$0"; exit 0 ;;
        *) echo "Unbekannte Option: $arg"; exit 2 ;;
    esac
done

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_DIR" || exit 1

if [ -t 1 ]; then
    C_STEP=$'\033[36m'; C_OK=$'\033[32m'; C_WARN=$'\033[33m'; C_DIM=$'\033[90m'; C_END=$'\033[0m'
else
    C_STEP=""; C_OK=""; C_WARN=""; C_DIM=""; C_END=""
fi
step() { printf '\n%s==> %s%s\n' "$C_STEP" "$1" "$C_END"; }
ok()   { printf '    %s[OK]%s  %s\n' "$C_OK" "$C_END" "$1"; }
skip() { printf '    %s[--]  %s%s\n' "$C_DIM" "$1" "$C_END"; }
warn() { printf '    %s[!]%s   %s\n' "$C_WARN" "$C_END" "$1"; }

case "$(uname -s)" in
    Darwin) CLAUDE_CFG="$HOME/Library/Application Support/Claude/claude_desktop_config.json" ;;
    *)      CLAUDE_CFG="${XDG_CONFIG_HOME:-$HOME/.config}/Claude/claude_desktop_config.json" ;;
esac
TOKEN_DIR="$HOME/.garminconnect"
VENV_PY="$PROJECT_DIR/.venv/bin/python"

echo ""
echo "==================================================================="
echo "  claude-garmin – Deinstallation (Mac)"
echo "==================================================================="
echo ""
echo "Wird entfernt:"
echo "  - der Eintrag \"garmin\" in der Claude-Desktop-Konfiguration"
[ "$KEEP_TOKENS" = 0 ]   && echo "  - Garmin-Tokens in $TOKEN_DIR"
[ "$KEEP_ENV" = 0 ]      && echo "  - .env (Garmin-E-Mail) in $PROJECT_DIR"
[ "$KEEP_VENV" = 0 ]     && echo "  - Python-Umgebung .venv in $PROJECT_DIR"
[ "$KEEP_COMMANDS" = 0 ] && echo "  - /activities in ~/.claude/commands (nur unveränderte Kopien)"
echo ""
echo "Bleibt: uv, Claude Desktop und die Projektdateien."
echo ""

if [ "$FORCE" = 0 ]; then
    read -r -p "Fortfahren? [j/N] " answer
    case "$answer" in
        [jJyY]*) ;;
        *) echo "Abgebrochen."; exit 0 ;;
    esac
fi

# ----------------------------------------------------------------------------
# 1. Eintrag aus der Claude-Desktop-Konfiguration entfernen
# ----------------------------------------------------------------------------
step "Claude-Desktop-Konfiguration"
find_python() {
    if [ -x "$VENV_PY" ]; then echo "$VENV_PY"; return 0; fi
    for uv in "$(command -v uv 2>/dev/null)" "$HOME/.local/bin/uv" /opt/homebrew/bin/uv /usr/local/bin/uv; do
        if [ -n "$uv" ] && [ -x "$uv" ]; then
            py="$("$uv" python find 2>/dev/null)" && [ -n "$py" ] && { echo "$py"; return 0; }
        fi
    done
    return 1
}
if [ ! -f "$CLAUDE_CFG" ]; then
    skip "Keine Konfiguration gefunden"
elif PY="$(find_python)"; then
    "$PY" - "$CLAUDE_CFG" <<'PY'
import json, sys
path = sys.argv[1]
try:
    with open(path, encoding="utf-8") as f:
        cfg = json.load(f)
except ValueError:
    print("    [!]   Konfiguration ist kein gültiges JSON, nichts geändert")
    sys.exit(0)
servers = cfg.get("mcpServers") if isinstance(cfg, dict) else None
if isinstance(servers, dict) and "garmin" in servers:
    del servers["garmin"]
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print("    [OK]  Eintrag \"garmin\" entfernt")
else:
    print("    [--]  Kein Eintrag \"garmin\" vorhanden")
PY
else
    warn "Kein Python gefunden. Entferne den Block \"garmin\" bitte von Hand aus:"
    warn "$CLAUDE_CFG"
fi

# ----------------------------------------------------------------------------
# 2. Garmin-Tokens
# ----------------------------------------------------------------------------
step "Garmin-Tokens"
if [ "$KEEP_TOKENS" = 1 ]; then skip "behalten (--keep-tokens)"
elif [ -d "$TOKEN_DIR" ]; then rm -rf "$TOKEN_DIR" && ok "$TOKEN_DIR entfernt"
else skip "keine vorhanden"; fi

# ----------------------------------------------------------------------------
# 3. .env
# ----------------------------------------------------------------------------
step ".env"
if [ "$KEEP_ENV" = 1 ]; then skip "behalten (--keep-env)"
elif [ -f .env ]; then rm -f .env && ok ".env entfernt"
else skip "keine vorhanden"; fi

# ----------------------------------------------------------------------------
# 4. .venv
# ----------------------------------------------------------------------------
step "Python-Umgebung .venv"
if [ "$KEEP_VENV" = 1 ]; then skip "behalten (--keep-venv)"
elif [ -d .venv ]; then rm -rf .venv && ok ".venv entfernt"
else skip "keine vorhanden"; fi

# ----------------------------------------------------------------------------
# 5. Claude-Code-Befehle
# ----------------------------------------------------------------------------
step "Claude-Code-Befehle"
CMD_SRC="$PROJECT_DIR/.claude/commands"
CMD_DST="$HOME/.claude/commands"
if [ "$KEEP_COMMANDS" = 1 ]; then
    skip "behalten (--keep-commands)"
elif [ -d "$CMD_SRC" ]; then
    for f in "$CMD_SRC"/*.md; do
        [ -e "$f" ] || continue
        name="$(basename "$f")"
        target="$CMD_DST/$name"
        if [ ! -f "$target" ]; then
            skip "/${name%.md} nicht installiert"
        elif cmp -s "$f" "$target"; then
            rm -f "$target"
            if [ -f "$target.bak" ]; then
                mv "$target.bak" "$target" && ok "/${name%.md} entfernt, frühere eigene Version wiederhergestellt"
            else
                ok "/${name%.md} entfernt"
            fi
        else
            warn "/${name%.md} wurde verändert und bleibt erhalten: $target"
        fi
    done
fi

find "$PROJECT_DIR" -name __pycache__ -type d -prune -exec rm -rf {} + 2>/dev/null

echo ""
echo "==================================================================="
echo "  ${C_OK}Deinstallation abgeschlossen.${C_END}"
echo "==================================================================="
echo "Beende Claude Desktop (⌘Q) und öffne es neu, damit der Connector verschwindet."
echo ""
