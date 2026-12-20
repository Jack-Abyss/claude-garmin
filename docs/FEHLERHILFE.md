# Troubleshooting, updating, uninstalling (English)

[← Back to README](../README.md) · Häufige Probleme auf Deutsch: [SCHNELLSTART.md](SCHNELLSTART.md#hilfe-bei-problemen)

## Troubleshooting

**Claude doesn't show the "garmin" connector**
- Did you **fully restart** Claude Desktop? (also close it from the tray icon, or run `Get-Process claude | Stop-Process -Force`)
- Verify the config was written in the correct location. **Store version**:
  ```powershell
  Get-ChildItem "$env:LOCALAPPDATA\Packages\Claude_pzs8sxrjxfjjc\LocalCache\Roaming\Claude\claude_desktop_config.json" | Get-Content
  ```
  **Classic version**:
  ```powershell
  Get-Content "$env:APPDATA\Claude\claude_desktop_config.json"
  ```
- Check the Claude logs (Store version):
  ```powershell
  Get-ChildItem "$env:LOCALAPPDATA\Packages\Claude_pzs8sxrjxfjjc\LocalCache\Roaming\Claude\logs"
  ```
- If something is wrong: `.\install.bat -Reconfigure` redoes the setup.
- **macOS:** quit Claude Desktop with **⌘Q** (closing the window is not enough). The config is at `~/Library/Application Support/Claude/claude_desktop_config.json`, the logs at `~/Library/Logs/Claude/` (look for `mcp-server-garmin.log`):
  ```bash
  cat ~/Library/Application\ Support/Claude/claude_desktop_config.json
  ls ~/Library/Logs/Claude/
  ```
  To redo the setup: `./install.command --reconfigure` in Terminal, inside the project folder.

**macOS: "install.command cannot be opened because it is from an unidentified developer"**
- Right-click `install.command` → **Open** → **Open**. On macOS 15 or newer: **System Settings → Privacy & Security**, scroll down and click **Open Anyway**.
- Or open Terminal, `cd` into the project folder and run `bash install.command`.

**macOS: "permission denied" when starting `install.command`**
- The zip lost the executable flag. Run once in Terminal, inside the project folder: `chmod +x install.command uninstall.command`.

**"Garmin login failed... cached tokens are missing or expired"**
- Tell Claude *"log me in to Garmin again"* — it opens the browser login page. (Terminal alternative: `python garmin_mcp.py login`.) Tokens expire every few months or if Garmin invalidates the session.

**Lots of `null` values in `get_recovery` / `get_training_load`**
- Advanced metrics (training readiness, HRV, training load, body battery) require compatible devices: Forerunner 255 / 265 / 955 / 965, Fenix 6 Pro+, Venu 2+, Epix, etc. Older devices don't compute them, so Garmin simply doesn't have the data — the connector returns `null` faithfully.

**`GarminConnectTooManyRequestsError` (429)**
- Garmin rate-limits. Wait 5-10 minutes before retrying. Tools fetch in parallel but moderately — this usually only happens during heavy testing.

**`pip install` fails on `curl_cffi`**
- Make sure you have Python 3.11+ (not 3.9 or earlier). `python --version` should say 3.11.x, 3.12.x, or 3.13.x.

---

## Updating

When new versions are released:

```powershell
cd "C:\path\to\claude-garmin"
git pull
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt --upgrade
```

On macOS:

```bash
cd ~/Documents/claude-garmin   # your project folder
git pull                       # or download and extract the zip again
./install.command              # installs new dependencies, keeps login and settings
```

Then restart Claude Desktop. If you use the `.mcpb` extension instead, simply download the [latest garmin.mcpb](https://github.com/VZurvan/claude-garmin/releases/latest/download/garmin.mcpb) and double-click it again.

---

## Uninstall

Double-click **`uninstall.bat`** (or run `.\scripts\uninstall.ps1` in PowerShell).

The script asks for confirmation and then removes:
- the `garmin` entry from `claude_desktop_config.json` (both Store and classic)
- Garmin tokens in `~/.garminconnect/`
- the `.venv` virtualenv
- the `.env` file with your credentials
- the `/activities` command in `~\.claude\commands\` (only if you haven't edited it)

It **does NOT touch** Python, Claude Desktop, or the project source files.

Optional flags:
```powershell
.\uninstall.bat -KeepTokens   # keep the Garmin tokens
.\uninstall.bat -KeepEnv      # keep the .env credentials
.\uninstall.bat -KeepVenv     # keep the virtualenv
.\uninstall.bat -KeepCommands # keep the /activities command
.\uninstall.bat -Force        # skip the confirmation prompt
```

**macOS:** double-click **`uninstall.command`**. It removes the same things (config entry, tokens, `.venv`, `.env`, unmodified `/activities`) and leaves `uv` and Claude Desktop in place. Options in Terminal:
```bash
./uninstall.command --keep-tokens --keep-env --keep-venv --keep-commands --force
```
An extension installed from `garmin.mcpb` is removed in Claude Desktop under **Settings → Extensions** (on both systems).

To also remove Python or Claude Desktop (Windows):
```powershell
winget uninstall Python.Python.3.12
winget uninstall Anthropic.Claude
```
