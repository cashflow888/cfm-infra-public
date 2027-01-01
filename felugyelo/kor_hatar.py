"""Cycle and threshold constants with environment overrides.

Defaults keep a monitoring cycle inside a four-minute window. Each value can
be overridden with a FELUGYELO_*_SEC environment variable.
"""

from __future__ import annotations

import os

HATAR_SEC = 210
SZOLGALTATAS_SEC = 240
DEPLOY_SEC = 90
MERES_SEC = 30
FETCH_SEC = 20
MERGE_SEC = 70

_ENV_NEVEK = {
    "hatar": "FELUGYELO_HATAR_SEC",
    "szolgaltatas": "FELUGYELO_SZOLGALTATAS_SEC",
    "deploy": "FELUGYELO_DEPLOY_SEC",
    "meres": "FELUGYELO_MERES_SEC",
    "fetch": "FELUGYELO_FETCH_SEC",
    "merge": "FELUGYELO_MERGE_SEC",
}

_ALAP = {
    "hatar": HATAR_SEC,
    "szolgaltatas": SZOLGALTATAS_SEC,
    "deploy": DEPLOY_SEC,
    "meres": MERES_SEC,
    "fetch": FETCH_SEC,
    "merge": MERGE_SEC,
}


def env_int(name, default):
    """Read a positive integer from the environment, else return default."""
    raw = os.environ.get(name)
    if raw is None or str(raw).strip() == "":
        return int(default)
    try:
        value = int(str(raw).strip())
    except (TypeError, ValueError):
        return int(default)
    if value <= 0:
        return int(default)
    return value


def kuszob(nev):
    """Return the named threshold in seconds, honoring environment overrides."""
    kulcs = str(nev or "").strip().lower()
    if kulcs not in _ALAP:
        raise KeyError(f"unknown threshold: {nev!r}")
    return env_int(_ENV_NEVEK[kulcs], _ALAP[kulcs])


def hatar_sec():
    return kuszob("hatar")


def szolgaltatas_sec():
    return kuszob("szolgaltatas")


def deploy_sec():
    return kuszob("deploy")


def meres_sec():
    return kuszob("meres")


def fetch_sec():
    return kuszob("fetch")


def merge_sec():
    return kuszob("merge")


def kor_belefer(eltelt_sec, hatar=None):
    """Return True when elapsed seconds stay within the cycle limit."""
    try:
        eltelt = float(eltelt_sec)
    except (TypeError, ValueError):
        return False
    limit = hatar_sec() if hatar is None else int(hatar)
    return 0 <= eltelt <= limit
