"""Unit tests for the public internal-identifier guard.

Fixtures use invented example tokens only. The live denylist is never
embedded here; tests pass a synthetic list through the environment.
"""

from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GUARD = ROOT / "scripts" / "ci_internal_id_guard.py"

sys.path.insert(0, str(ROOT / "scripts"))
import ci_internal_id_guard  # noqa: E402

# Invented tokens for the synthetic denylist. Not real identifiers.
FIXTURE_HOST = "denied-host.example.invalid"
FIXTURE_BOT = "example-bot-id-fixture"
FIXTURE_PERSON = "Example Person Fixture"


def _b64_denylist(items: list[dict[str, str]]) -> str:
    payload = json.dumps({"items": items}, separators=(",", ":")).encode("utf-8")
    return base64.b64encode(payload).decode("ascii")


def _fixture_secret() -> str:
    return _b64_denylist(
        [
            {"category": "hostname", "value": FIXTURE_HOST},
            {"category": "bot-id", "value": FIXTURE_BOT},
            {"category": "person", "value": FIXTURE_PERSON},
        ]
    )


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _run_guard(
    root: Path,
    secret: str | None = None,
) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env.pop("INTERNAL_ID_DENYLIST_B64", None)
    if secret is not None:
        env["INTERNAL_ID_DENYLIST_B64"] = secret
    return subprocess.run(
        [sys.executable, str(GUARD), "--root", str(root)],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )


def _combined(result: subprocess.CompletedProcess[str]) -> str:
    return f"{result.stdout}\n{result.stderr}"


def _assert_redacted(result: subprocess.CompletedProcess[str], *needles: str) -> None:
    blob = _combined(result)
    for needle in needles:
        assert needle not in blob
        assert needle.casefold() not in blob.casefold()


def test_clean_tree_is_green(tmp_path: Path) -> None:
    _write(tmp_path / "README.md", "public fixture\n")
    result = _run_guard(tmp_path)
    assert result.returncode == 0, result.stderr
    assert "PASS" in result.stdout


def test_clean_tree_with_synthetic_secret_is_green(tmp_path: Path) -> None:
    _write(tmp_path / "notes.txt", "nothing forbidden here\n")
    result = _run_guard(tmp_path, secret=_fixture_secret())
    assert result.returncode == 0, result.stderr
    _assert_redacted(result, FIXTURE_HOST, FIXTURE_BOT, FIXTURE_PERSON)


def test_denylist_hit_is_redacted(tmp_path: Path) -> None:
    _write(tmp_path / "leak.txt", f"see {FIXTURE_HOST} in this line\n")
    result = _run_guard(tmp_path, secret=_fixture_secret())
    assert result.returncode == 1
    assert "leak.txt:1:hostname" in result.stdout
    _assert_redacted(result, FIXTURE_HOST, FIXTURE_BOT, FIXTURE_PERSON)
    for line in result.stdout.splitlines():
        parts = line.split(":")
        assert len(parts) == 3
        assert parts[2] in {"hostname", "bot-id", "person", "rfc1918", "internal-path"}


def test_filename_denylist_hit(tmp_path: Path) -> None:
    target = tmp_path / f"{FIXTURE_BOT}.txt"
    _write(target, "filename carries the synthetic token\n")
    result = _run_guard(tmp_path, secret=_fixture_secret())
    assert result.returncode == 1
    assert f"{FIXTURE_BOT}.txt:0:bot-id" in result.stdout
    _assert_redacted(result, FIXTURE_HOST, FIXTURE_PERSON)
    # The filename itself is a location, not a printed denylist dump.
    assert FIXTURE_BOT in result.stdout


def test_generic_patterns_without_secret(tmp_path: Path) -> None:
    private_ip = ".".join(("192", "168", "10", "20"))
    internal_home = "/" + "home" + "/" + "exampleuser"
    internal_lib = "/" + "var" + "/" + "lib" + "/" + "example-service"
    _write(
        tmp_path / "generic.txt",
        f"addr {private_ip}\npath {internal_home}\nlib {internal_lib}\n",
    )
    result = _run_guard(tmp_path, secret=None)
    assert result.returncode == 1
    assert "generic.txt:1:rfc1918" in result.stdout
    assert "generic.txt:2:internal-path" in result.stdout
    assert "generic.txt:3:internal-path" in result.stdout
    blob = _combined(result)
    assert private_ip not in blob
    assert internal_home not in blob
    assert internal_lib not in blob


def test_invalid_secret_does_not_echo_payload(tmp_path: Path) -> None:
    _write(tmp_path / "ok.txt", "clean\n")
    broken = base64.b64encode(b'{"items":[{"category":"hostname","value":"' + FIXTURE_HOST.encode() + b'"}]}').decode(
        "ascii"
    )
    # Truncate so decoding fails; the fixture token must still stay out of logs.
    result = _run_guard(tmp_path, secret=broken[:-4] + "!!!!")
    assert result.returncode == 1
    _assert_redacted(result, FIXTURE_HOST)
    assert "could not be loaded" in result.stderr


def test_commit_message_denylist_hit(tmp_path: Path) -> None:
    _write(tmp_path / "ok.txt", "clean\n")
    subprocess.run(["git", "init"], cwd=tmp_path, check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.email", "dev@example.invalid"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "config", "user.name", "Example Dev"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
    )
    subprocess.run(["git", "add", "ok.txt"], cwd=tmp_path, check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", f"mention {FIXTURE_PERSON} in the message"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
    )
    result = _run_guard(tmp_path, secret=_fixture_secret())
    assert result.returncode == 1
    assert ":person" in result.stdout
    assert "commit:" in result.stdout
    _assert_redacted(result, FIXTURE_PERSON, FIXTURE_HOST, FIXTURE_BOT)


def test_current_repo_generic_scan_is_green() -> None:
    result = _run_guard(ROOT, secret=None)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "PASS" in result.stdout


def test_module_load_denylist_absent(monkeypatch) -> None:
    monkeypatch.delenv("INTERNAL_ID_DENYLIST_B64", raising=False)
    assert ci_internal_id_guard.load_denylist() is None
