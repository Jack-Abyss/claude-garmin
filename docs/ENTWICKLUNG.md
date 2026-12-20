# Development and releases (English)

[← Back to README](../README.md)

## Tech stack

- Python 3.11+
- [`mcp`](https://github.com/modelcontextprotocol/python-sdk) — official MCP SDK
- [`garminconnect`](https://github.com/cyberjunky/python-garminconnect) — Garmin Connect wrapper
- [`curl_cffi`](https://github.com/lexiforest/curl_cffi) — required for TLS fingerprinting against Garmin
- [`python-dotenv`](https://pypi.org/project/python-dotenv/) — `.env` loading
- `garmin_personal_api.py` — optional read-only client for Garmin's official personal API key (stdlib only, mimics the `garminconnect` methods the tools use). Offline tests: `python -m pytest tests/test_personal_api.py`

The server runs **only locally** on your computer (Windows or macOS), over stdio. No Garmin data leaves your machine outside the regular conversation between Claude Desktop (local) and Anthropic's API (when you chat).

---

## Releasing a new version (maintainers)

Every version gets a git tag `vX.Y.Z`. Pushing the tag starts the GitHub Action [`release.yml`](../.github/workflows/release.yml), which checks that the tag matches the version in `manifest.json` / `pyproject.toml`, runs a smoke test, builds `garmin.mcpb` and publishes it as a GitHub release.

```powershell
.\scripts\release.ps1 -Version 1.2.0 -Push
```

`scripts/release.ps1` sets the version in both files, commits, creates the tag and (with `-Push`) pushes commit and tag. Without `-Push` everything stays local. A release can be rebuilt later from the **Actions** tab (*Release → Run workflow*, enter the tag).

---

## Contributing

Issues and pull requests welcome. Areas of interest:
- Linux installer (macOS has `install.command`; on Linux `scripts/install.sh` works but writes to `~/.config/Claude`, untested with a real Claude client)
- Testing `install.command` on more macOS versions (Intel and Apple Silicon)
- Additional tools (sleep details, hydration, women's health metrics, swim-specific dynamics)
- Pinning more activity type keys in the swim/bike/run buckets
