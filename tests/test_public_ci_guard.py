"""Unit tests for the static public CI guard."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
GUARD = ROOT / "scripts" / "ci_public_guard.py"

sys.path.insert(0, str(ROOT / "scripts"))
import ci_public_guard  # noqa: E402


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _valid_workflow() -> str:
    return """
name: ci
on:
  pull_request:
  push:
    branches: [main]
permissions:
  contents: read
jobs:
  lint:
    runs-on: ubuntu-latest
    timeout-minutes: 15
    steps:
      - run: echo ok
""".lstrip()


def _valid_circle(resource_class: str = "small") -> str:
    return f"""
version: 2.1
parameters:
  resource_class:
    type: enum
    enum: ["{resource_class}"]
    default: {resource_class}
jobs:
  lint:
    docker:
      - image: cimg/python:3.13
    resource_class: << parameters.resource_class >>
    steps:
      - run: echo ok
workflows:
  ci:
    jobs:
      - lint
""".lstrip()


def _run_guard(root: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(GUARD), "--root", str(root)],
        check=False,
        capture_output=True,
        text=True,
    )


def test_current_repo_ci_files_pass() -> None:
    errors = ci_public_guard.check_repo(ROOT)
    assert errors == []
    result = _run_guard(ROOT)
    assert result.returncode == 0, result.stderr
    assert "PASS" in result.stdout


def test_self_hosted_runner_fails(tmp_path: Path) -> None:
    workflow = _valid_workflow().replace("ubuntu-latest", "self-hosted")
    _write(tmp_path / ".github" / "workflows" / "ci.yml", workflow)
    _write(tmp_path / ".circleci" / "config.yml", _valid_circle("small"))
    errors = ci_public_guard.check_repo(tmp_path)
    assert errors
    assert any("self-hosted" in item for item in errors)
    result = _run_guard(tmp_path)
    assert result.returncode == 1


def test_pull_request_target_fails(tmp_path: Path) -> None:
    workflow = _valid_workflow().replace("pull_request:", "pull_request_target:")
    _write(tmp_path / ".github" / "workflows" / "ci.yml", workflow)
    _write(tmp_path / ".circleci" / "config.yml", _valid_circle("small"))
    errors = ci_public_guard.check_repo(tmp_path)
    assert errors
    assert any("pull_request_target" in item for item in errors)
    result = _run_guard(tmp_path)
    assert result.returncode == 1


def test_circleci_medium_without_oom_evidence_fails(tmp_path: Path) -> None:
    _write(tmp_path / ".github" / "workflows" / "ci.yml", _valid_workflow())
    _write(tmp_path / ".circleci" / "config.yml", _valid_circle("medium"))
    errors = ci_public_guard.check_repo(tmp_path)
    assert errors
    assert any("medium" in item or "small" in item for item in errors)
    result = _run_guard(tmp_path)
    assert result.returncode == 1


def test_circleci_small_passes(tmp_path: Path) -> None:
    _write(tmp_path / ".github" / "workflows" / "ci.yml", _valid_workflow())
    _write(tmp_path / ".circleci" / "config.yml", _valid_circle("small"))
    errors = ci_public_guard.check_repo(tmp_path)
    assert errors == []
    result = _run_guard(tmp_path)
    assert result.returncode == 0, result.stderr


def test_write_all_permissions_fail(tmp_path: Path) -> None:
    workflow = """
name: ci
on:
  pull_request:
permissions: write-all
jobs:
  lint:
    runs-on: ubuntu-latest
    steps:
      - run: echo ok
""".lstrip()
    _write(tmp_path / ".github" / "workflows" / "ci.yml", workflow)
    _write(tmp_path / ".circleci" / "config.yml", _valid_circle("small"))
    errors = ci_public_guard.check_repo(tmp_path)
    assert errors
    result = _run_guard(tmp_path)
    assert result.returncode == 1
