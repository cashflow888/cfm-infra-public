#!/usr/bin/env python3
"""Deterministic stdlib-only pytest file sharding for public CI runners."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

GYOKER = Path(__file__).resolve().parents[1]


def list_test_files(tests_dir):
    """Return sorted test_*.py files under tests_dir."""
    root = Path(tests_dir)
    if not root.is_dir():
        return []
    return sorted(path for path in root.glob("test_*.py") if path.is_file())


def shard_fajlok(fajlok, shard, shards):
    """Split files across shards with 1-based shard indexes."""
    lista = sorted(str(path) for path in fajlok)
    if shards < 1 or shard < 1 or shard > shards:
        raise ValueError("rossz shard")
    return [name for index, name in enumerate(lista) if index % shards == (shard - 1)]


def pytest_command(workers, basetemp, fajlok):
    workers_text = str(workers or "auto").strip()
    if workers_text in ("0", "1", "no", "nincs"):
        cmd = [sys.executable, "-m", "pytest", "-p", "no:xdist", "-q"]
    else:
        cmd = [sys.executable, "-m", "pytest", "-n", workers_text, "-q"]
    if basetemp:
        cmd.extend(["--basetemp", str(basetemp)])
    cmd.extend(fajlok)
    return cmd


def main(argv=None):
    parser = argparse.ArgumentParser(description="File-level pytest sharding")
    parser.add_argument("--shard", type=int, required=True)
    parser.add_argument("--shards", type=int, default=1)
    parser.add_argument("--workers", default="auto")
    parser.add_argument("--basetemp", default="")
    parser.add_argument("--tests-dir", default=str(GYOKER / "tests"))
    parser.add_argument(
        "--list",
        action="store_true",
        help="Print selected test files and exit without running pytest",
    )
    args = parser.parse_args(argv)

    fajlok = list_test_files(args.tests_dir)
    try:
        valasztott = shard_fajlok(fajlok, args.shard, args.shards)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    if args.list:
        for name in valasztott:
            print(name)
        return 0

    if not valasztott:
        print("ures shard")
        return 0

    cmd = pytest_command(args.workers, args.basetemp, valasztott)
    return subprocess.call(cmd, cwd=str(GYOKER))


if __name__ == "__main__":
    raise SystemExit(main())
