#!/usr/bin/env python3
"""Public-repo internal-identifier guard.

Loads INTERNAL_ID_DENYLIST_B64 in memory when present. The decoded list and
any matched text are never printed. Without the secret, generic structural
patterns run instead. Findings report only file, line, and category.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ENV_NAME = "INTERNAL_ID_DENYLIST_B64"
ALLOWED_CATEGORIES = frozenset({"hostname", "bot-id", "person"})
SKIP_DIR_NAMES = frozenset(
    {
        ".git",
        "__pycache__",
        ".pytest_cache",
        ".mypy_cache",
        ".venv",
        "venv",
        "node_modules",
    }
)
MAX_TEXT_BYTES = 2_000_000

RFC1918_RE = re.compile(
    r"\b(?:"
    r"10\.(?:25[0-5]|2[0-4]\d|1?\d?\d)\.(?:25[0-5]|2[0-4]\d|1?\d?\d)\.(?:25[0-5]|2[0-4]\d|1?\d?\d)"
    r"|172\.(?:1[6-9]|2\d|3[01])\.(?:25[0-5]|2[0-4]\d|1?\d?\d)\.(?:25[0-5]|2[0-4]\d|1?\d?\d)"
    r"|192\.168\.(?:25[0-5]|2[0-4]\d|1?\d?\d)\.(?:25[0-5]|2[0-4]\d|1?\d?\d)"
    r")\b"
)
# Require a path component so bare prefixes used as negative fixtures stay clean.
INTERNAL_PATH_RE = re.compile(r"(?:/var/lib/|/home/)[A-Za-z0-9._-]+")

GENERIC_RFC1918 = "rfc1918"
GENERIC_INTERNAL_PATH = "internal-path"


class GuardLoadError(Exception):
    """Denylist could not be loaded. Message must stay generic."""


def _secret_raw() -> str:
    return str(os.environ.get(ENV_NAME, "") or "").strip()


def load_denylist() -> list[tuple[str, str]] | None:
    """Return (category, casefolded value) pairs, or None when the secret is absent."""
    raw = _secret_raw()
    if not raw:
        return None
    try:
        decoded = base64.b64decode(raw, validate=True)
        payload = json.loads(decoded.decode("utf-8"))
    except Exception:
        raise GuardLoadError("denylist could not be loaded") from None
    if not isinstance(payload, dict):
        raise GuardLoadError("denylist could not be loaded")
    items = payload.get("items")
    if not isinstance(items, list):
        raise GuardLoadError("denylist could not be loaded")
    loaded: list[tuple[str, str]] = []
    for item in items:
        if not isinstance(item, dict):
            raise GuardLoadError("denylist could not be loaded")
        category = str(item.get("category", "")).strip()
        value = str(item.get("value", "")).strip()
        if not value:
            continue
        if category not in ALLOWED_CATEGORIES:
            continue
        loaded.append((category, value.casefold()))
    return loaded


def _is_probably_binary(sample: bytes) -> bool:
    return b"\x00" in sample


def _read_text(path: Path) -> str | None:
    try:
        size = path.stat().st_size
    except OSError:
        return None
    if size > MAX_TEXT_BYTES:
        return None
    try:
        data = path.read_bytes()
    except OSError:
        return None
    if _is_probably_binary(data[:8192]):
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def _relpath(root: Path, path: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return path.name


def _denylist_hits(text: str, denylist: list[tuple[str, str]]) -> list[str]:
    folded = text.casefold()
    categories: list[str] = []
    seen: set[str] = set()
    for category, value in denylist:
        if value and value in folded and category not in seen:
            seen.add(category)
            categories.append(category)
    return categories


def _generic_hits(text: str) -> list[str]:
    categories: list[str] = []
    if RFC1918_RE.search(text):
        categories.append(GENERIC_RFC1918)
    if INTERNAL_PATH_RE.search(text):
        categories.append(GENERIC_INTERNAL_PATH)
    return categories


def _scan_text(
    label: str,
    text: str,
    denylist: list[tuple[str, str]] | None,
    use_generic: bool,
) -> list[tuple[str, int, str]]:
    findings: list[tuple[str, int, str]] = []
    lines = text.splitlines() or [""]
    for index, line in enumerate(lines, start=1):
        categories: list[str] = []
        if denylist:
            categories.extend(_denylist_hits(line, denylist))
        if use_generic:
            categories.extend(_generic_hits(line))
        for category in categories:
            findings.append((label, index, category))
    return findings


def _iter_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = [name for name in dirnames if name not in SKIP_DIR_NAMES]
        current = Path(dirpath)
        for name in filenames:
            path = current / name
            if path.is_symlink():
                continue
            if path.is_file():
                files.append(path)
    files.sort()
    return files


def scan_working_tree(
    root: Path,
    denylist: list[tuple[str, str]] | None,
    use_generic: bool,
) -> list[tuple[str, int, str]]:
    findings: list[tuple[str, int, str]] = []
    for path in _iter_files(root):
        rel = _relpath(root, path)
        name_hits: list[str] = []
        if denylist:
            name_hits.extend(_denylist_hits(rel, denylist))
            name_hits.extend(_denylist_hits(path.name, denylist))
        if use_generic:
            name_hits.extend(_generic_hits(rel))
            name_hits.extend(_generic_hits(path.name))
        seen_name: set[str] = set()
        for category in name_hits:
            if category in seen_name:
                continue
            seen_name.add(category)
            findings.append((rel, 0, category))
        text = _read_text(path)
        if text is None:
            continue
        findings.extend(_scan_text(rel, text, denylist, use_generic))
    return findings


def scan_commit_messages(
    root: Path,
    denylist: list[tuple[str, str]] | None,
    use_generic: bool,
) -> list[tuple[str, int, str]]:
    try:
        proc = subprocess.run(
            ["git", "-C", str(root), "log", "--format=%H%x00%B%x00"],
            check=False,
            capture_output=True,
            text=True,
        )
    except (FileNotFoundError, OSError):
        return []
    if proc.returncode != 0 or not proc.stdout:
        return []
    findings: list[tuple[str, int, str]] = []
    chunks = proc.stdout.split("\x00")
    index = 0
    while index + 1 < len(chunks):
        sha = chunks[index].strip()
        body = chunks[index + 1]
        index += 2
        if not sha:
            continue
        label = f"commit:{sha[:12]}"
        findings.extend(_scan_text(label, body, denylist, use_generic))
    return findings


def collect_findings(root: Path) -> list[tuple[str, int, str]]:
    denylist = load_denylist()
    # Generic structural patterns always run so fork PRs and secret-backed
    # scans both reject private addresses and internal path shapes.
    use_generic = True
    findings = scan_working_tree(root, denylist, use_generic)
    findings.extend(scan_commit_messages(root, denylist, use_generic))
    unique: list[tuple[str, int, str]] = []
    seen: set[tuple[str, int, str]] = set()
    for item in findings:
        if item in seen:
            continue
        seen.add(item)
        unique.append(item)
    return unique


def format_finding(path: str, line: int, category: str) -> str:
    return f"{path}:{line}:{category}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Public internal-identifier guard")
    parser.add_argument(
        "--root",
        default=".",
        help="Repository root to inspect (default: current directory)",
    )
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()
    try:
        findings = collect_findings(root)
    except GuardLoadError:
        print("internal id guard: denylist could not be loaded", file=sys.stderr)
        return 1
    except Exception:
        print("internal id guard: error", file=sys.stderr)
        return 1
    if findings:
        for path, line, category in findings:
            print(format_finding(path, line, category))
        return 1
    print("internal id guard: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
