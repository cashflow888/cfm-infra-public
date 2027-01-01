"""Wake-dedup napló. Tíz percen belül ugyanarra a célra nincs második wake.

A napló a config.data_dir() / INFRA_DATA_DIR alatti state könyvtárba kerül,
alapértelmezés ./data. A közös cél különleges kezelése az
INFRA_WAKE_KOZOS_CEL értékétől függ; alapérték nincs. Ugyanaz a bc vagy PR,
CI-HIANY vagy CA-VEGE: második üzenet nincs.
"""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from felugyelo import config

_PERC = 10
_MAX = 500
_BC = re.compile(r"(bc[-_][A-Za-z0-9]+)")
_PR = re.compile(r"([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)#(\d+)")


def _most(now):
    pillanat = now or datetime.now(timezone.utc)
    if pillanat.tzinfo is None:
        pillanat = pillanat.replace(tzinfo=timezone.utc)
    return pillanat.astimezone(timezone.utc)


def _iso(now):
    return _most(now).strftime("%Y-%m-%dT%H:%M:%SZ")


def _ido(szoveg):
    if not szoveg:
        return None
    try:
        dt = datetime.fromisoformat(str(szoveg).replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def kozos_cel():
    """Return the configured shared wake target, or empty when unset."""
    nyers = os.environ.get("INFRA_WAKE_KOZOS_CEL")
    if nyers and str(nyers).strip():
        return str(nyers).strip()
    return ""


def _ut(cfg):
    return Path(config.data_dir(cfg)) / "state" / "wake-naplo.json"


def _olvas(cfg):
    ut = _ut(cfg)
    if not ut.is_file():
        return []
    try:
        adat = json.loads(ut.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    if isinstance(adat, dict):
        adat = adat.get("tetelek")
    return adat if isinstance(adat, list) else []


def _ir(cfg, sorok):
    ut = _ut(cfg)
    ut.parent.mkdir(parents=True, exist_ok=True)
    ut.write_text(
        json.dumps({"tetelek": sorok[-_MAX:]}, ensure_ascii=False),
        encoding="utf-8",
    )


def esemeny_kulcsok(ref, esemeny=""):
    """CI-HIANY vagy CA-VEGE, a bc és a PR azonosítói."""
    szoveg = f"{esemeny or ''} {ref or ''}"
    nagy = szoveg.upper()
    fajtak = []
    if "CI-HIANY" in nagy:
        fajtak.append("CI-HIANY")
    if "CA-VEGE" in nagy:
        fajtak.append("CA-VEGE")
    if not fajtak:
        return set()
    azon = set()
    for fajta in fajtak:
        for m in _BC.finditer(szoveg):
            azon.add((fajta, m.group(1)))
        for m in _PR.finditer(szoveg):
            azon.add((fajta, f"{m.group(1)}#{m.group(2)}"))
    return azon


def naplo(cfg, *, cel, ref, ok, forras, wake=True, now=None, conn=None):
    """Egy wake vagy egy elküldött esemény. Titok nincs a sorban."""
    now = _most(now)
    sor = {
        "ts": _iso(now),
        "cel": str(cel or "")[:80],
        "ref": str(ref or "")[:180],
        "ok": " ".join(str(ok or "").split())[:180],
        "forras": str(forras or "")[:40],
        "wake": bool(wake),
    }
    sorok = _olvas(cfg)
    sorok.append(sor)
    _ir(cfg, sorok)
    if conn is not None and sor["wake"]:
        kozos = kozos_cel()
        kozos_forras = bool(kozos) and sor["forras"].upper() == kozos.upper()
        try:
            conn.execute(
                "INSERT INTO rules_log(ts,rule_id,severity,action,detail) VALUES(?,?,?,?,?)",
                (
                    sor["ts"],
                    "wake_notify",
                    "INFO",
                    "kozos_wake" if kozos_forras else "supervisor_wake",
                    f"{sor['cel']} {sor['ref']} {sor['ok']}"[:500],
                ),
            )
            conn.commit()
        except Exception:
            pass
    return sor


def _friss_sorok(cfg, now, perc=_PERC):
    hatar = _most(now) - timedelta(minutes=float(perc))
    ki = []
    for sor in _olvas(cfg):
        if not isinstance(sor, dict) or not sor.get("wake"):
            continue
        ts = _ido(sor.get("ts"))
        if ts is None or ts < hatar:
            continue
        ki.append(sor)
    return ki


def friss(cfg, cel, *, forras, now=None, perc=_PERC):
    """Volt-e wake ennek a célnak a forrástól a percablakon belül.

    Ha a cél megegyezik az INFRA_WAKE_KOZOS_CEL értékkel, bármely forrás számít.
    """
    cel = str(cel or "")
    forras = str(forras or "")
    kozos = kozos_cel()
    kozos_e = bool(kozos) and cel.upper() == kozos.upper()
    for sor in _friss_sorok(cfg, now, perc):
        if str(sor.get("cel") or "").upper() != cel.upper():
            continue
        if kozos_e or str(sor.get("forras") or "") == forras:
            return sor
    return None


def dupla_ref(cfg, ref, esemeny="", *, now=None):
    """Ugyanaz a bc vagy PR, CI-HIANY vagy CA-VEGE, már naplózva."""
    kulcs = esemeny_kulcsok(ref, esemeny)
    if not kulcs:
        return False
    for sor in _olvas(cfg):
        if not isinstance(sor, dict):
            continue
        if kulcs & esemeny_kulcsok(sor.get("ref"), sor.get("ok")):
            return True
    return False


def szur_dupla(cfg, tetelek):
    """A már kiment CA-VEGE vagy CI-HIANY ugyanarra a bc-re vagy PR-re kiesik."""
    ki = []
    latott = set()
    for sor in tetelek or []:
        kulcs = esemeny_kulcsok(sor.get("ref"), sor.get("esemeny"))
        if kulcs and (dupla_ref(cfg, sor.get("ref"), sor.get("esemeny")) or (kulcs & latott)):
            continue
        latott |= kulcs
        ki.append(sor)
    return ki
