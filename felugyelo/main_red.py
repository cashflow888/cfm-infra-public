"""MAIN_RED kivétel. A többi biztonsági kapu változatlan.

A régi kivétel a cím és a címke (CI-javítás, main-fix, revert). Ha a PR CI-je
zöld és a diff érinti a main utolsó piros futásának bukó tesztfájljait, a
kapu javító PR-ként engedi. Ha ez nem dönthető el, a BLOCK és az ébresztés
a ``gh pr edit N --add-label main-fix`` parancsot mondja.
"""

from __future__ import annotations

import re

_CIMKE = re.compile(r"CI-jav[ií]t[aá]s|main-fix|\brevert\b", re.I)
_FAIL = re.compile(r"^(?:FAILED|ERROR|FAIL)\s+", re.I)


def _fajl(szoveg):
    nyers = str(szoveg or "").strip().replace("\\", "/")
    if not nyers:
        return ""
    nyers = _FAIL.sub("", nyers)
    nyers = nyers.split()[-1] if nyers.split() else nyers
    nyers = nyers.split("::", 1)[0].strip().lstrip("./")
    if not nyers or nyers in (".", ".."):
        return ""
    return nyers[:240]


def _lista(ertek):
    if ertek is None:
        return None
    if isinstance(ertek, str):
        ertek = [ertek]
    if not isinstance(ertek, (list, tuple)):
        return None
    return [_fajl(egy) for egy in ertek if _fajl(egy)]


def _forras(cfg, pr, kulcs, hook):
    if kulcs in pr and pr.get(kulcs) is not None:
        return _lista(pr.get(kulcs))
    fn = (cfg or {}).get(hook) if isinstance(cfg, dict) else None
    if not callable(fn):
        return None
    try:
        return _lista(fn(pr.get("repo"), pr.get("pr"), pr.get("main_run_id")))
    except Exception:
        return None


def _metszet(diff, buko):
    for egyik in diff:
        for masik in buko:
            if egyik == masik or egyik.endswith("/" + masik) or masik.endswith("/" + egyik):
                return True
    return False


def _cimke_alapjan(pr):
    """A régi cím- és címkekivétel. A fájldöntés ezt nem veszi el."""
    if _CIMKE.search(str(pr.get("cim") or pr.get("title") or "")):
        return True
    cimkek = pr.get("cimkek") or pr.get("labels") or []
    if isinstance(cimkek, str):
        cimkek = [cimkek]
    for lab in cimkek:
        nev = lab.get("name") if isinstance(lab, dict) else lab
        if _CIMKE.search(str(nev or "")):
            return True
    return False


def cimke_parancs(pr):
    try:
        szam = int(pr.get("pr") or pr.get("number") or 0)
    except (TypeError, ValueError):
        szam = 0
    if szam < 1:
        return "gh pr edit N --add-label main-fix"
    return f"gh pr edit {szam} --add-label main-fix"


def dontes(cfg, pr, kimenet=""):
    """enged, marad vagy cimke.

    enged: zöld CI és a diff érinti a main bukó tesztfájlját, vagy a régi
    cím/címke kivétel. marad: a MAIN_RED kapu marad. cimke: a fájllista
    nem dönthető el, a parancs a main-fix címke.
    """
    adat = pr if isinstance(pr, dict) else {}
    parancs = cimke_parancs(adat)
    if str(adat.get("ci") or "") != "zold":
        return {"dontes": "marad", "parancs": "", "ok": "ci"}
    piros = bool(adat.get("main_piros")) or "MAIN_RED" in str(kimenet or "")
    if not piros:
        return {"dontes": "marad", "parancs": "", "ok": "main"}
    if _cimke_alapjan(adat):
        return {"dontes": "enged", "parancs": "", "ok": "cimke"}
    diff = _forras(cfg, adat, "pr_utak", "main_red_diff")
    buko = _forras(cfg, adat, "main_buko", "main_red_buko")
    if diff is None or buko is None or not diff or not buko:
        return {"dontes": "cimke", "parancs": parancs, "ok": "nem_dontheto"}
    if _metszet(diff, buko):
        return {"dontes": "enged", "parancs": "", "ok": "javito"}
    return {"dontes": "marad", "parancs": "", "ok": "nem_erint"}


def shell_kiegeszit(argv):
    """A guarded kimenetéhez. Eldönthetetlen MAIN_RED: a címkeparancs.

    Hálózat nincs: a fájllista nélkül a parancs a BLOCK mellé kerül.
    """
    pr = 0
    repo = ""
    for arg in argv or []:
        szoveg = str(arg or "")
        if szoveg.isdigit() and 1 <= len(szoveg) <= 6:
            pr = int(szoveg)
        elif szoveg.count("/") == 1 and not szoveg.startswith("-"):
            repo = szoveg
    if pr < 1:
        return ""
    return cimke_parancs({"pr": pr, "repo": repo})
