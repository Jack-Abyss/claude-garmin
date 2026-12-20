"""Secret guard for Claude Code (PreToolUse hook on Write/Edit/MultiEdit).

Blocks writes that would put passwords, tokens, API keys or private keys
into repository files. Claude Code passes the tool call as JSON on stdin;
exit code 2 blocks the call and shows stderr to Claude.

Tests, `.env.example` and this guard itself are exempt so that patterns
can be documented and tested.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import PurePath

# Files where example secrets are expected (placeholders, test fixtures).
EXEMPT_PATTERNS = (
    re.compile(r"(^|/)tests?/"),
    re.compile(r"(^|/)test_[^/]*\.py$"),
    re.compile(r"(^|/)\.env(\.example)?$"),  # .env is gitignored: the right place
    re.compile(r"(^|/)\.claude/hooks/secret_guard\.py$"),
)

# Values that are clearly placeholders, not real secrets.
PLACEHOLDER = re.compile(
    r"^(|\.\.\.|x+|\*+|<[^>]*>|\$\{?[A-Z0-9_]+\}?|your[_-]?.*|dein.*|changeme|example.*|placeholder|none|null|true|false)$",
    re.IGNORECASE,
)

ASSIGNMENT = re.compile(
    r"""(?ix)
    \b(garmin_password|password|passwort|passwd|pwd|secret|api[_-]?key|access[_-]?token|refresh[_-]?token|client[_-]?secret|consumer[_-]?secret)\b
    \s*[:=]\s*
    (["']?)([^\s"'`,;)]+)
    """
)

RAW_PATTERNS = (
    ("Private Key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("JWT", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}")),
    ("GitHub-Token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}")),
    ("Anthropic-Schlüssel", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}")),
    ("AWS-Schlüssel", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
)


def is_exempt(path: str) -> bool:
    normalized = PurePath(path).as_posix()
    return any(p.search(normalized) for p in EXEMPT_PATTERNS)


def looks_like_secret(value: str, quoted: bool) -> bool:
    """Quoted literals count from 4 chars; unquoted text only if it mixes
    letters and digits (prose like `password: non-empty` and code like
    `password = os.environ[...]` stay allowed)."""
    if quoted:
        return len(value) >= 4
    return len(value) >= 8 and bool(re.search(r"[A-Za-z]", value)) and bool(re.search(r"\d", value))


def find_secrets(text: str) -> list[str]:
    findings: list[str] = []
    for name, pattern in RAW_PATTERNS:
        if pattern.search(text):
            findings.append(name)
    for match in ASSIGNMENT.finditer(text):
        key, quoted, value = match.group(1), match.group(2), match.group(3)
        if PLACEHOLDER.match(value) or not looks_like_secret(value, bool(quoted)):
            continue
        findings.append(f"Zuweisung an `{key}`")
    return findings


def written_text(tool_input: dict) -> str:
    parts = [tool_input.get("content", ""), tool_input.get("new_string", "")]
    for edit in tool_input.get("edits", []) or []:
        parts.append(edit.get("new_string", ""))
    return "\n".join(p for p in parts if isinstance(p, str))


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        return 0  # Not our business; never break Claude Code on bad input.
    tool_input = event.get("tool_input") or {}
    path = tool_input.get("file_path", "")
    if not path or is_exempt(path):
        return 0
    findings = find_secrets(written_text(tool_input))
    if not findings:
        return 0
    print(
        f"Secret-Guard: {', '.join(sorted(set(findings)))} in {path} blockiert. "
        "Geheimnisse gehören in .env (gitignored) oder in die Erweiterungs-Einstellungen, "
        "nie ins Repo. Platzhalter wie <dein-passwort> sind erlaubt.",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    sys.exit(main())
