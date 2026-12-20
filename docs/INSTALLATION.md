# Installation (English)

[← Back to README](../README.md) · Kurzfassung auf Deutsch: [SCHNELLSTART.md](SCHNELLSTART.md)

## Easiest install: one-click extension (recommended for beginners)

Works on **Windows and macOS**. No terminal, no Python setup, no config files.

1. Install [Claude Desktop](https://claude.ai/download) and sign in.
2. Download **[`garmin.mcpb`](https://github.com/VZurvan/claude-garmin/releases/latest/download/garmin.mcpb)** (direct link to the latest release; all versions are on the [Releases](https://github.com/VZurvan/claude-garmin/releases) page).
3. **Double-click** `garmin.mcpb` (or drag it into Claude Desktop → *Settings → Extensions*) and click **Install**. The email and language fields are optional.
4. In a new chat, write: *"Connect me to Garmin"*. A login page opens in your browser — enter your Garmin email, password and (if you use it) the MFA code **there**, never in the chat. The password goes only to Garmin and is not stored.
5. Click **+ → garmin** in the chat box and pick a ready-made prompt, e.g. **Getting started**, **Recovery today** or **Weekly review**.

> The extension uses Claude Desktop's Python runtime (`uv`), which downloads Python and the dependencies on first start — the first start can take a minute. If Claude Desktop reports that `uv` is missing, install it once and restart Claude Desktop: on Windows `winget install astral-sh.uv`, on macOS `curl -LsSf https://astral.sh/uv/install.sh | sh` in Terminal (or `brew install uv`).

*For developers only:* `scripts/build_mcpb.ps1` is **not** an installer — it builds the `garmin.mcpb` file that is then uploaded to a GitHub release (needs Node.js; output: `dist\garmin.mcpb`).

---

## Quick install with a script (Windows)

1. Download the zip from the **[Releases](https://github.com/VZurvan/claude-garmin/releases)** page (or `git clone`) and extract it wherever you like.
2. **Double-click `install.bat`**.
3. The script will:
   - Install Python 3.12 if missing (via winget)
   - Install Claude Desktop if missing (via winget)
   - Create the `.venv` virtualenv and install dependencies
   - Ask for your **Garmin email and password**. Only the email is saved (in the local `.env`); the password is used once for the login and is **never written to disk** (see [Password handling](#password-handling))
   - Ask whether **MFA (2FA)** is enabled: if yes, it warns you to have your authenticator app ready before triggering the login prompt
   - Run a one-time Garmin login (caches the OAuth token in `~/.garminconnect/`, auto-refreshed for months)
   - Detect whether you have Claude Desktop **Microsoft Store** or **classic** and write the config to the correct path (smart merge if you already have other MCP servers configured)
   - Copy the Claude Code command **`/activities`** to `~\.claude\commands\`, so it works in every Claude Code session (an existing, different copy is backed up as `activities.md.bak`)
4. Open Claude Desktop and try: *"How's my recovery today?"*

To re-configure later (change password, re-login after the tokens expired — asks for email and password again):
```powershell
.\install.bat -Reconfigure
```

To **uninstall** cleanly (removes Claude entry, tokens, .venv, .env — leaves Python and Claude Desktop in place):
```powershell
.\uninstall.bat
```

If something fails during install, take a screenshot of the output. Prefer to do every step by hand? Follow the manual guide below.

---

## Quick install with a script (macOS)

1. Download the [zip of the repository](https://github.com/VZurvan/claude-garmin/archive/refs/heads/main.zip) (or `git clone`) and extract it wherever you like, e.g. in *Documents*.
2. **Double-click `install.command`**. A Terminal window opens.
   If macOS blocks it ("unidentified developer"): right-click → **Open** → **Open**; on macOS 15+ go to **System Settings → Privacy & Security** and click **Open Anyway**. You can also run `bash install.command` in Terminal from the project folder.
3. The script (`scripts/install.sh`) will:
   - Install [`uv`](https://docs.astral.sh/uv/) if missing (official installer into `~/.local/bin`, no Homebrew or admin rights needed)
   - Check that Claude Desktop is in */Applications* and open the download page if not
   - Create the `.venv` with Python 3.12 (uv downloads Python itself, the old system Python of macOS is not used) and install the dependencies
   - Ask for your **Garmin email** (saved in `.env`) and run the one-time Garmin login; the password and MFA code are asked by the login itself, typed hidden and **never written to disk**
   - Add the `garmin` entry to `~/Library/Application Support/Claude/claude_desktop_config.json` (smart merge, other MCP servers and settings stay; an invalid file is kept as `.bak`)
   - Copy the Claude Code command **`/activities`** to `~/.claude/commands/`
4. Quit Claude Desktop with **⌘Q**, reopen it and try: *"How's my recovery today?"*

Re-login or change the email (in Terminal, inside the project folder):
```bash
./install.command --reconfigure
```

Uninstall: double-click **`uninstall.command`** (options: `--keep-tokens`, `--keep-env`, `--keep-venv`, `--keep-commands`, `--force`).

Use either the `.mcpb` extension **or** the script, not both, otherwise Claude shows two Garmin connectors.

---

## Manual install (Windows)

> ⏱️ Total time: ~10 minutes the first time.
>
> All commands run in **PowerShell**. Open it via Start menu → type "PowerShell" → Enter.

### 1. Install Python 3.12

Check if it's already installed:

```powershell
python --version
```

If you see `Python 3.12.x` or `3.13.x`, jump to step 2. If you see an error or it redirects you to the Microsoft Store, install via winget:

```powershell
winget install --id Python.Python.3.12 --silent --accept-source-agreements --accept-package-agreements
```

Then **close and reopen PowerShell** (to reload the PATH) and verify:

```powershell
python --version
```

### 2. Install Claude Desktop

```powershell
winget install --id Anthropic.Claude --accept-source-agreements --accept-package-agreements
```

Open Claude Desktop at least once (search "Claude" in the Start menu), sign in with your Anthropic account, then **close it completely** (also from the tray icon, bottom right). You'll reopen it after configuring the connector.

### 3. Get the connector

If you have `git`:

```powershell
cd $HOME\Desktop
git clone https://github.com/VZurvan/claude-garmin.git
cd claude-garmin
```

Otherwise download the zip from GitHub, extract it wherever you like, and `cd` into it in PowerShell:

```powershell
cd "C:\path\to\claude-garmin"
```

### 4. Install dependencies

Create the virtualenv and install the libraries:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

> If PowerShell blocks venv activation with an execution policy error, run once:
> ```powershell
> Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
> ```
> Then try activating again.

### 5. Set Garmin credentials

```powershell
Copy-Item .env.example .env
notepad .env
```

Replace the placeholder with your real Garmin Connect email:

```
GARMIN_EMAIL=you@email.com
```

Save and close notepad. You don't need to put your password in the file: the login in the next step asks for it.

> Your credentials stay **on your machine**. The `.env` file is git-ignored. The library authenticates directly with `sso.garmin.com` and saves an OAuth token under `~/.garminconnect/` that auto-refreshes. The password is only needed for that first login.

### Password handling

The password is **optional** once you are logged in:

| Situation | Password needed? |
|---|---|
| First install (`install.bat`) | Yes, once (plus the MFA code if enabled) |
| Using Claude / the connector | No — runs on the cached tokens |
| Re-running `install.bat` | No — existing `.env` and tokens are kept |
| Tokens expired (after months) | Yes, once: `.\install.bat -Reconfigure` |

- `install.bat` asks for the password with hidden input, passes it to the login only for that one process, and **does not store it**.
- `python garmin_mcp.py login` asks for it in the terminal if `GARMIN_PASSWORD` is not set.
- You *can* still set `GARMIN_PASSWORD=` in `.env` (older installs have it). Then the connector can re-login on its own when the tokens expire — at the cost of keeping the password in plain text. If you remove it, delete the line; nothing else changes.
- If the tokens are rejected and no password is set, the connector keeps the token cache and tells you to run `.\install.bat -Reconfigure`.

### 6. One-time Garmin login

```powershell
python garmin_mcp.py login
```

Expected output:

```
Garmin Connect login...
OK. Tokens saved in C:\Users\<you>\.garminconnect
```

You'll be asked for your Garmin password (input is hidden). If you have **MFA enabled** on your Garmin account, you'll be asked for the code here too — only this once. From then on tokens refresh automatically and you won't need to log in again (typically for months).

### 7. (Optional but recommended) Verify the data flow

Before wiring up Claude Desktop, run a direct test that calls the main tools and prints the JSON they return:

```powershell
python tests\test_tools.py
```

If you see reasonable numbers (training readiness, HRV, recent activities, etc.) you're good. If you see lots of `null` values for HRV / training readiness / body battery, that's normal for older devices that don't support those metrics.

Test a single tool:

```powershell
python tests\test_tools.py recovery
python tests\test_tools.py fitness
python tests\test_tools.py activities
```

### 8. Wire it to Claude Desktop

Create (or update) the Claude Desktop config file:

```powershell
$cfg = "$env:APPDATA\Claude\claude_desktop_config.json"
New-Item -ItemType Directory -Force -Path (Split-Path $cfg) | Out-Null

$projDir = (Get-Location).Path -replace '\\','/'
$pythonExe = "$projDir/.venv/Scripts/python.exe"
$mcpScript = "$projDir/garmin_mcp.py"

@"
{
  "mcpServers": {
    "garmin": {
      "command": "$pythonExe",
      "args": ["$mcpScript"]
    }
  }
}
"@ | Set-Content -Path $cfg -Encoding utf8

Write-Host "Config written to: $cfg"
Get-Content $cfg
```

> If you already had a `claude_desktop_config.json` with other MCP servers, **don't** run the block above (it would overwrite the file). Open it manually with `notepad $env:APPDATA\Claude\claude_desktop_config.json` and add only the `"garmin"` key under `mcpServers`.

### 9. Restart Claude Desktop and try it

1. Open Claude Desktop from the Start menu.
2. Start a new chat.
3. Look under **Connectors** (or **Tools**, depending on UI version) — you should see the **garmin** tools (28).
4. Type a test question:

   > How's my recovery today?

5. Claude will ask permission to use the `get_recovery` tool the first time — approve it. You'll get a reply grounded in your real numbers.

---

## Logging in again (tokens expired)

Garmin logins last for months, but eventually expire. You don't need the terminal for that any more: just tell Claude *"log me in to Garmin again"*. The `garmin_login` tool opens a local login page (served on `127.0.0.1` only, with a random one-time URL) and `garmin_status` confirms it worked. Terminal alternative: `python garmin_mcp.py login`.

---

## Optional: Garmin personal API key

As a second, optional sign-in the server accepts Garmin's official personal API key (Garmin Connect web → Settings → Personal API Key). Put it into the extension setting *Garmin personal API key* (stored in the OS keychain) or into `.env` as `GARMIN_API_KEY=...`. With the default `GARMIN_AUTH=auto` the normal login is used when present and the key only fills in when that login is missing or expired; the checkbox *Use only the personal API key* (or `GARMIN_AUTH=api_key` in `.env`) uses only the key, `GARMIN_AUTH=login` never uses it.

The key is read-only and covers only activities, sleep, HRV, body battery, stress and resting heart rate. Tools that need more (training status, records, gear, plans, ...) answer with `available: false` instead of empty data. Details in German: [API-SCHLUESSEL.md](API-SCHLUESSEL.md).

---

## Lifecycle — it does NOT run 24/7

The connector is **not a Windows service**, **doesn't start at boot**, **doesn't stay resident**:

- Claude Desktop spawns it as a **child process** only when the app is open
- While idle (no tool calls), footprint is ~10 MB RAM, 0% CPU — heavy imports (`garminconnect`, `curl_cffi`) are lazy and only load on the first tool call
- When you close Claude Desktop, the server process exits automatically
- No network ports opened: it speaks stdio with Claude Desktop only

In short: if you don't open Claude Desktop, nothing is running.
