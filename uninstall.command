#!/usr/bin/env bash
# Doppelklick-Deinstaller für macOS: startet scripts/uninstall.sh im Terminal.
# Optionen im Terminal: ./uninstall.command --keep-tokens | --keep-env | --keep-venv | --keep-commands | --force
cd "$(dirname "$0")" || exit 1
bash scripts/uninstall.sh "$@"
status=$?
echo ""
if [ $status -ne 0 ]; then echo "=== Deinstallation mit Fehlern abgebrochen. ==="; fi
read -r -n 1 -s -p "Taste drücken zum Schließen …"
echo ""
exit $status
