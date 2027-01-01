"""Manual-work signal and dedup helpers using UTC timestamps.

A signal is written to rules_log. No work row is created.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from felugyelo.ido import parse_z, utc_now_iso


def _now():
    return utc_now_iso()


def jelzes(conn, ok, detail, log=None):
    """Record a rule-violation signal. Does not create a work row."""
    szoveg = f"{ok} {detail}"[:500]
    try:
        conn.execute(
            "INSERT INTO rules_log(ts,rule_id,severity,action,detail) VALUES(?,?,?,?,?)",
            (_now(), "kezi", "WARN", "szabaly_sertes", szoveg),
        )
        conn.commit()
    except Exception:
        return 0
    if log:
        log.info("szabaly_sertes %s", szoveg[:180])
    return 1


def mar_jelezve(conn, reszlet, ablak_sec=None, now=None):
    """Return True when the same detail was already signaled.

    When ablak_sec is set, only rows inside that UTC window count as duplicates.
    """
    reszlet = str(reszlet)[:500]
    if ablak_sec is None:
        row = conn.execute(
            """SELECT id FROM rules_log
               WHERE action='szabaly_sertes' AND detail=? LIMIT 1""",
            (reszlet,),
        ).fetchone()
        return row is not None

    try:
        ablak = int(ablak_sec)
    except (TypeError, ValueError):
        ablak = 0
    if ablak <= 0:
        return False

    if now is None:
        most = datetime.now(timezone.utc)
    elif isinstance(now, datetime):
        most = now if now.tzinfo else now.replace(tzinfo=timezone.utc)
        most = most.astimezone(timezone.utc)
    else:
        most = parse_z(now) or datetime.now(timezone.utc)

    hatar = most - timedelta(seconds=ablak)
    rows = conn.execute(
        """SELECT ts FROM rules_log
           WHERE action='szabaly_sertes' AND detail=?""",
        (reszlet,),
    ).fetchall()
    for row in rows:
        ts = row[0] if not isinstance(row, dict) else row.get("ts")
        parsed = parse_z(ts)
        if parsed is not None and parsed >= hatar:
            return True
    return False
