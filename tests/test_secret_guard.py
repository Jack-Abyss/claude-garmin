"""Unit tests for .claude/hooks/secret_guard.py (no network, no Garmin login).

Run: python -m unittest discover -s tests -p "test_*guard*.py"
"""
import json
import subprocess
import sys
import unittest
from pathlib import Path

GUARD = Path(__file__).resolve().parent.parent / ".claude" / "hooks" / "secret_guard.py"

# Built from parts so this file never contains a complete fake secret.
FAKE_GH_TOKEN = "ghp_" + "A1b2C3d4" * 5
FAKE_PRIVATE_KEY = "-----BEGIN " + "RSA PRIVATE KEY-----\nMIIE...\n"


def run_guard(file_path: str, content: str, tool: str = "Write") -> subprocess.CompletedProcess:
    key = "content" if tool == "Write" else "new_string"
    event = {"tool_name": tool, "tool_input": {"file_path": file_path, key: content}}
    return subprocess.run(
        [sys.executable, str(GUARD)],
        input=json.dumps(event),
        capture_output=True,
        text=True,
        check=False,
    )


class SecretGuardBlocks(unittest.TestCase):
    def test_write_quotedPassword_blocks(self):
        result = run_guard("garmin_mcp.py", 'password = "sommerlauf"')
        self.assertEqual(result.returncode, 2)
        self.assertIn("Secret-Guard", result.stderr)

    def test_edit_githubToken_blocks(self):
        result = run_guard("docs/TOOLS.md", f"token {FAKE_GH_TOKEN}", tool="Edit")
        self.assertEqual(result.returncode, 2)

    def test_write_privateKey_blocks(self):
        result = run_guard("scripts/key.txt", FAKE_PRIVATE_KEY)
        self.assertEqual(result.returncode, 2)

    def test_write_unquotedMixedValue_blocks(self):
        result = run_guard("README.md", "GARMIN_PASSWORD=Lauf2027Berg")
        self.assertEqual(result.returncode, 2)


class SecretGuardAllows(unittest.TestCase):
    def test_write_codeReference_allows(self):
        result = run_guard("garmin_mcp.py", 'password = os.environ.get("GARMIN_PASSWORD")')
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_write_placeholder_allows(self):
        result = run_guard("docs/INSTALLATION.md", "GARMIN_PASSWORD=<dein-passwort>")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_write_emptyValueInProse_allows(self):
        result = run_guard("docs/INSTALLATION.md", "You can set `GARMIN_PASSWORD=` in `.env`.")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_write_dotEnv_allows(self):
        result = run_guard(".env", 'GARMIN_PASSWORD="sommerlauf"')
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_write_testFile_allows(self):
        result = run_guard("tests/test_login.py", 'password = "sommerlauf"')
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_invalidJson_allows(self):
        result = subprocess.run(
            [sys.executable, str(GUARD)], input="kein json", capture_output=True, text=True, check=False
        )
        self.assertEqual(result.returncode, 0)


if __name__ == "__main__":
    unittest.main()
