"""Heartbeat and HTTP status classification without host or URL literals."""

from __future__ import annotations

OSZTALYOK = ("loop", "halozat", "auth", "szerver")


def osztaly_post(http, rc, err):
    """Classify a heartbeat POST result as auth, szerver, or halozat."""
    szoveg = (err or "").lower()
    try:
        kod = int(http) if http is not None and str(http) != "na" else None
    except (TypeError, ValueError):
        kod = None
    if kod in (401, 403) or "token" in szoveg or "auth" in szoveg or "unauthorized" in szoveg:
        return "auth"
    if kod is not None and 500 <= kod <= 599:
        return "szerver"
    if rc not in (0, None) or kod is None or "timeout" in szoveg or "network" in szoveg or "ssh" in szoveg:
        return "halozat"
    return "halozat"


def kieses_ok(extra, detail=""):
    """Read the outage class from the latest heartbeat signal."""
    extra = extra or {}
    if extra.get("hb_loop_alive") is False:
        return "loop"
    ok = str(extra.get("hb_fail_ok") or "")
    if ok in OSZTALYOK:
        return ok
    szoveg = (detail or "").lower()
    if "nincs hb" in szoveg and extra.get("hb_loop_alive") is not True:
        return "loop"
    if "token" in szoveg or "auth" in szoveg:
        return "auth"
    if "5" in szoveg and "http" in szoveg:
        return "szerver"
    return "halozat"
