#!/usr/bin/env python3
"""Static public-CI guard: GitHub-hosted runners, fork-PR safety, CircleCI small."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError as exc:  # pragma: no cover - CI installs pyyaml
    raise SystemExit("ci_public_guard: PyYAML is required (pip install pyyaml)") from exc


GITHUB_HOSTED_RUNNERS = frozenset(
    {
        "ubuntu-latest",
        "ubuntu-24.04",
        "ubuntu-22.04",
        "ubuntu-20.04",
        "ubuntu-24.04-arm",
        "ubuntu-22.04-arm",
        "windows-latest",
        "windows-2025",
        "windows-2022",
        "windows-2019",
        "macos-latest",
        "macos-15",
        "macos-14",
        "macos-13",
        "macos-15-xlarge",
        "macos-14-xlarge",
        "macos-13-xlarge",
        "macos-latest-xlarge",
        "macos-latest-large",
        "macos-15-large",
        "macos-14-large",
    }
)

MACOS_SESSION_WORKFLOW = "macos-session.yml"
MACOS_SESSION_JOB = "session"
MACOS_SESSION_RUNS_ON = "${{ inputs.runner_label || 'macos-15' }}"
MACOS_SESSION_RUNNER_OPTIONS = ["macos-15", "macos-14", "macos-13"]

CIRCLE_SMALL = "small"
CIRCLE_LARGER_CLASSES = (
    "medium",
    "medium+",
    "large",
    "xlarge",
    "2xlarge",
    "2xlarge+",
)
OOM_MARKER = "# OOM-EVIDENCE:"
RESOURCE_CLASS_LINE = re.compile(
    r"resource_class\s*:\s*['\"]?([A-Za-z0-9_.+-]+)",
    re.IGNORECASE,
)
PARAM_RESOURCE_CLASS = re.compile(
    r"<<\s*parameters\.resource_class\s*>>",
    re.IGNORECASE,
)


class GuardError(Exception):
    """Raised when a public CI policy is violated."""


def _load_yaml(path: Path) -> Any:
    try:
        with path.open(encoding="utf-8") as handle:
            return yaml.safe_load(handle)
    except yaml.YAMLError as exc:
        raise GuardError(f"{path}: invalid YAML ({exc})") from exc


def _workflow_on(data: dict[str, Any]) -> Any:
    # PyYAML 1.1 treats the bare key `on` as boolean True.
    if "on" in data:
        return data["on"]
    if True in data:
        return data[True]
    return None


def _event_names(on_value: Any) -> set[str]:
    names: set[str] = set()
    if on_value is None:
        return names
    if isinstance(on_value, str):
        names.add(on_value)
        return names
    if isinstance(on_value, list):
        for item in on_value:
            if isinstance(item, str):
                names.add(item)
        return names
    if isinstance(on_value, dict):
        names.update(str(key) for key in on_value.keys())
    return names


def _flatten_runs_on(runs_on: Any) -> list[str]:
    labels: list[str] = []
    if runs_on is None:
        return labels
    if isinstance(runs_on, str):
        labels.append(runs_on)
        return labels
    if isinstance(runs_on, list):
        for item in runs_on:
            labels.extend(_flatten_runs_on(item))
        return labels
    if isinstance(runs_on, dict):
        for key, value in runs_on.items():
            labels.append(str(key))
            labels.extend(_flatten_runs_on(value))
        return labels
    labels.append(str(runs_on))
    return labels


def _is_macos_session_workflow_path(path: Path) -> bool:
    parts = path.resolve().parts
    return (
        len(parts) >= 3
        and parts[-1] == MACOS_SESSION_WORKFLOW
        and parts[-2] == "workflows"
        and parts[-3] == ".github"
    )


def _macos_session_runner_choice_ok(data: dict[str, Any]) -> bool:
    on_value = _workflow_on(data)
    if not isinstance(on_value, dict):
        return False
    if set(str(key) for key in on_value.keys()) != {"workflow_dispatch"}:
        return False
    dispatch = on_value.get("workflow_dispatch")
    if not isinstance(dispatch, dict):
        return False
    inputs = dispatch.get("inputs")
    if not isinstance(inputs, dict):
        return False
    runner = inputs.get("runner_label")
    if not isinstance(runner, dict):
        return False
    if str(runner.get("type", "")).strip() != "choice":
        return False
    if str(runner.get("default", "")).strip() != "macos-15":
        return False
    options = runner.get("options")
    if not isinstance(options, list):
        return False
    return [str(item) for item in options] == MACOS_SESSION_RUNNER_OPTIONS


def _allowed_macos_session_runs_on(
    path: Path,
    job_name: str,
    runs_on: Any,
    data: dict[str, Any],
) -> bool:
    if not _is_macos_session_workflow_path(path):
        return False
    if str(job_name) != MACOS_SESSION_JOB:
        return False
    if not isinstance(runs_on, str) or runs_on.strip() != MACOS_SESSION_RUNS_ON:
        return False
    return _macos_session_runner_choice_ok(data)


def _permissions_contents_read(perm: Any, where: str) -> None:
    if perm is None:
        raise GuardError(f"{where}: permissions is required (contents: read)")
    if isinstance(perm, str):
        if perm.strip().lower() == "write-all":
            raise GuardError(f"{where}: permissions write-all is forbidden")
        raise GuardError(f"{where}: permissions must set contents: read")
    if not isinstance(perm, dict):
        raise GuardError(f"{where}: permissions must set contents: read")
    for key, value in perm.items():
        if str(value).strip().lower() == "write-all":
            raise GuardError(f"{where}: permissions write-all is forbidden")
        if str(key).strip().lower() == "write-all":
            raise GuardError(f"{where}: permissions write-all is forbidden")
    contents = perm.get("contents")
    if contents is None or str(contents).strip().lower() != "read":
        raise GuardError(f"{where}: permissions must default to contents: read")


def check_workflow_file(path: Path) -> list[str]:
    errors: list[str] = []
    raw = path.read_text(encoding="utf-8")
    if re.search(r"\bpull_request_target\b", raw):
        errors.append(f"{path}: pull_request_target is forbidden (fork-PR protection)")

    data = _load_yaml(path)
    if not isinstance(data, dict):
        errors.append(f"{path}: workflow root must be a mapping")
        return errors

    events = _event_names(_workflow_on(data))
    if "pull_request_target" in events:
        msg = f"{path}: pull_request_target is forbidden (fork-PR protection)"
        if msg not in errors:
            errors.append(msg)

    jobs = data.get("jobs")
    if not isinstance(jobs, dict) or not jobs:
        errors.append(f"{path}: workflow must define jobs")
        return errors

    top_perm = data.get("permissions")
    try:
        if top_perm is not None:
            _permissions_contents_read(top_perm, f"{path}: top-level")
        elif not any(isinstance(job, dict) and "permissions" in job for job in jobs.values()):
            raise GuardError(f"{path}: top-level or job-level permissions is required")
    except GuardError as exc:
        errors.append(str(exc))

    for job_name, job in jobs.items():
        where = f"{path}: job {job_name}"
        if not isinstance(job, dict):
            errors.append(f"{where}: job must be a mapping")
            continue

        if "permissions" in job:
            try:
                _permissions_contents_read(job.get("permissions"), where)
            except GuardError as exc:
                errors.append(str(exc))
        elif top_perm is None:
            errors.append(f"{where}: permissions is required (contents: read)")

        if "uses" in job and "runs-on" not in job:
            continue

        if "runs-on" not in job:
            errors.append(f"{where}: runs-on is required and must be GitHub-hosted")
            continue

        labels = _flatten_runs_on(job.get("runs-on"))
        joined = " ".join(labels).lower()
        if "self-hosted" in joined or re.search(r"self-hosted", str(job.get("runs-on")), re.I):
            errors.append(f"{where}: self-hosted runner is forbidden")
            continue
        if _allowed_macos_session_runs_on(path, str(job_name), job.get("runs-on"), data):
            continue
        if not labels:
            errors.append(f"{where}: runs-on must be a GitHub-hosted runner")
            continue
        for label in labels:
            token = label.strip()
            if token.lower() in {"group", "labels"}:
                continue
            if token not in GITHUB_HOSTED_RUNNERS:
                errors.append(
                    f"{where}: runs-on must be GitHub-hosted "
                    f"(got {token!r}; self-hosted is forbidden)"
                )
    return errors


def _circle_default_resource_class(data: dict[str, Any]) -> str | None:
    parameters = data.get("parameters")
    if not isinstance(parameters, dict):
        return None
    resource = parameters.get("resource_class")
    if isinstance(resource, dict):
        default = resource.get("default")
        return None if default is None else str(default)
    if isinstance(resource, str):
        return resource
    return None


def check_circleci_file(path: Path) -> list[str]:
    errors: list[str] = []
    raw = path.read_text(encoding="utf-8")
    data = _load_yaml(path)
    if not isinstance(data, dict):
        return [f"{path}: CircleCI config root must be a mapping"]

    default_rc = _circle_default_resource_class(data)
    if default_rc is None:
        # Allow job-level small when no pipeline parameter is declared,
        # but still require every concrete class to be small.
        pass
    elif default_rc != CIRCLE_SMALL:
        errors.append(
            f"{path}: default resource_class must be small (got {default_rc!r})"
        )

    parameters = data.get("parameters")
    if isinstance(parameters, dict) and isinstance(parameters.get("resource_class"), dict):
        enum_values = parameters["resource_class"].get("enum")
        if isinstance(enum_values, list):
            extras = [str(item) for item in enum_values if str(item) != CIRCLE_SMALL]
            if extras:
                errors.append(
                    f"{path}: resource_class enum may only contain small "
                    f"(got extra {extras})"
                )

    lines = raw.splitlines()
    saw_small = default_rc == CIRCLE_SMALL
    for index, line in enumerate(lines):
        if PARAM_RESOURCE_CLASS.search(line):
            saw_small = True
            continue
        match = RESOURCE_CLASS_LINE.search(line)
        if not match:
            continue
        klass = match.group(1)
        if klass == CIRCLE_SMALL:
            saw_small = True
            continue
        if klass.startswith("parameters.") or klass.startswith("<<"):
            continue
        window = "\n".join(lines[max(0, index - 1) : index + 1])
        if klass.lower() != CIRCLE_SMALL:
            if OOM_MARKER in window and klass.lower() in {
                item.lower() for item in CIRCLE_LARGER_CLASSES
            }:
                continue
            errors.append(
                f"{path}:{index + 1}: resource_class {klass!r} is forbidden; "
                f"default must be small unless {OOM_MARKER} is present"
            )

    jobs = data.get("jobs")
    if isinstance(jobs, dict):
        for job_name, job in jobs.items():
            if not isinstance(job, dict):
                continue
            rc = job.get("resource_class")
            if rc is None:
                if default_rc != CIRCLE_SMALL:
                    errors.append(
                        f"{path}: job {job_name} has no resource_class and "
                        "default is not small"
                    )
                continue
            rc_text = str(rc)
            if PARAM_RESOURCE_CLASS.search(rc_text):
                if default_rc != CIRCLE_SMALL:
                    errors.append(
                        f"{path}: job {job_name} uses parameters.resource_class "
                        "but the default is not small"
                    )
                else:
                    saw_small = True
                continue
            if rc_text == CIRCLE_SMALL:
                saw_small = True

    if not saw_small and default_rc != CIRCLE_SMALL:
        errors.append(f"{path}: default resource_class must be small")

    # Deduplicate while preserving order.
    unique: list[str] = []
    for item in errors:
        if item not in unique:
            unique.append(item)
    return unique


def check_repo(root: Path) -> list[str]:
    errors: list[str] = []
    workflows = root / ".github" / "workflows"
    workflow_files = []
    if workflows.is_dir():
        workflow_files = sorted(
            [
                path
                for path in workflows.iterdir()
                if path.is_file() and path.suffix in {".yml", ".yaml"}
            ]
        )
    if not workflow_files:
        errors.append(f"{workflows}: no GitHub workflow files found")
    for path in workflow_files:
        try:
            errors.extend(check_workflow_file(path))
        except GuardError as exc:
            errors.append(str(exc))

    circle = root / ".circleci" / "config.yml"
    if not circle.is_file():
        errors.append(f"{circle}: CircleCI config is required")
    else:
        try:
            errors.extend(check_circleci_file(circle))
        except GuardError as exc:
            errors.append(str(exc))
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Public CI static guard")
    parser.add_argument(
        "--root",
        default=".",
        help="Repository root to inspect (default: current directory)",
    )
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()
    errors = check_repo(root)
    if errors:
        print("public CI guard: FAIL", file=sys.stderr)
        for item in errors:
            print(f"  - {item}", file=sys.stderr)
        return 1
    print("public CI guard: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
