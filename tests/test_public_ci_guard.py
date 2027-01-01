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


def _macos_session_workflow(
    *,
    runs_on: str = "${{ inputs.runner_label || 'macos-15' }}",
    trigger_block: str | None = None,
    runner_type: str = "choice",
    runner_default: str = "macos-15",
    runner_options: list[str] | None = None,
    job_name: str = "session",
) -> str:
    options = runner_options or ["macos-15", "macos-14", "macos-13"]
    option_lines = "\n".join(f"          - {item}" for item in options)
    triggers = trigger_block or (
        "  workflow_dispatch:\n"
        "    inputs:\n"
        "      runner_label:\n"
        "        description: GitHub-hosted macOS runner label\n"
        "        required: false\n"
        f"        default: {runner_default}\n"
        f"        type: {runner_type}\n"
        "        options:\n"
        f"{option_lines}"
    )
    return f"""
name: macos-session
on:
{triggers}
permissions:
  contents: read
jobs:
  {job_name}:
    runs-on: {runs_on}
    timeout-minutes: 90
    steps:
      - run: echo ok
""".lstrip()


def _write_guard_repo(root: Path, workflow_name: str, workflow: str) -> None:
    _write(root / ".github" / "workflows" / workflow_name, workflow)
    _write(root / ".circleci" / "config.yml", _valid_circle("small"))


def test_macos_session_runner_choice_passes(tmp_path: Path) -> None:
    _write_guard_repo(tmp_path, "macos-session.yml", _macos_session_workflow())
    errors = ci_public_guard.check_repo(tmp_path)
    assert errors == []
    result = _run_guard(tmp_path)
    assert result.returncode == 0, result.stderr


def test_macos_session_runner_choice_rejected_in_other_workflow(tmp_path: Path) -> None:
    _write_guard_repo(tmp_path, "ci.yml", _macos_session_workflow())
    errors = ci_public_guard.check_repo(tmp_path)
    assert errors
    assert any("GitHub-hosted" in item for item in errors)
    result = _run_guard(tmp_path)
    assert result.returncode == 1


def test_macos_session_other_runs_on_expression_fails(tmp_path: Path) -> None:
    workflow = _macos_session_workflow(runs_on="${{ inputs.runner_label }}")
    _write_guard_repo(tmp_path, "macos-session.yml", workflow)
    errors = ci_public_guard.check_repo(tmp_path)
    assert errors
    assert any("GitHub-hosted" in item for item in errors)
    result = _run_guard(tmp_path)
    assert result.returncode == 1


def test_macos_session_self_hosted_runs_on_fails(tmp_path: Path) -> None:
    workflow = _macos_session_workflow(runs_on="self-hosted")
    _write_guard_repo(tmp_path, "macos-session.yml", workflow)
    errors = ci_public_guard.check_repo(tmp_path)
    assert errors
    assert any("self-hosted" in item for item in errors)
    result = _run_guard(tmp_path)
    assert result.returncode == 1


def test_macos_session_self_hosted_option_fails(tmp_path: Path) -> None:
    workflow = _macos_session_workflow(
        runner_options=["macos-15", "macos-14", "macos-13", "self-hosted"]
    )
    _write_guard_repo(tmp_path, "macos-session.yml", workflow)
    errors = ci_public_guard.check_repo(tmp_path)
    assert errors
    result = _run_guard(tmp_path)
    assert result.returncode == 1


def test_macos_session_extra_runner_option_fails(tmp_path: Path) -> None:
    workflow = _macos_session_workflow(
        runner_options=["macos-15", "macos-14", "macos-13", "macos-15-xlarge"]
    )
    _write_guard_repo(tmp_path, "macos-session.yml", workflow)
    errors = ci_public_guard.check_repo(tmp_path)
    assert errors
    assert any("GitHub-hosted" in item for item in errors)
    result = _run_guard(tmp_path)
    assert result.returncode == 1


def test_macos_session_extra_trigger_fails(tmp_path: Path) -> None:
    trigger_block = (
        "  workflow_dispatch:\n"
        "    inputs:\n"
        "      runner_label:\n"
        "        description: GitHub-hosted macOS runner label\n"
        "        required: false\n"
        "        default: macos-15\n"
        "        type: choice\n"
        "        options:\n"
        "          - macos-15\n"
        "          - macos-14\n"
        "          - macos-13\n"
        "  pull_request:"
    )
    workflow = _macos_session_workflow(trigger_block=trigger_block)
    _write_guard_repo(tmp_path, "macos-session.yml", workflow)
    errors = ci_public_guard.check_repo(tmp_path)
    assert errors
    assert any("GitHub-hosted" in item for item in errors)
    result = _run_guard(tmp_path)
    assert result.returncode == 1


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
