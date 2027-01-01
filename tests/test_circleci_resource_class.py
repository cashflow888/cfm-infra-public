"""CircleCI jobs must use a resource_class that CircleCI can resolve."""

from __future__ import annotations

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / ".circleci" / "config.yml"
EXPECTED_JOBS = ("gitleaks", "lint", "pytest")


def test_circleci_jobs_use_small_resource_class() -> None:
    data = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    assert data["version"] == 2.1
    jobs = data["jobs"]
    assert sorted(jobs) == sorted(EXPECTED_JOBS)
    for name in EXPECTED_JOBS:
        resource_class = jobs[name].get("resource_class")
        assert resource_class == "small", (
            f"{name} resource_class must be the literal small, got {resource_class!r}"
        )
