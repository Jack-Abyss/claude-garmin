#!/usr/bin/env bash
# Doppelklick-Installer für macOS: startet scripts/install.sh im Terminal.
# Optionen im Terminal: ./install.command --reconfigure | --skip-login
cd "$(dirname "$0")" || exit 1
bash scripts/install.sh "$@"
status=$?
echo ""
if [ $status -ne 0 ]; then echo "=== Installation mit Fehlern abgebrochen. ==="; fi
read -r -n 1 -s -p "Taste drücken zum Schließen …"
echo ""
exit $status
