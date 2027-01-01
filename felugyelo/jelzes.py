"""AI-free command prefixes for CI, merge, deploy, project-done, and skip.

The text starts with an AI-free supervisor command. Executor role names come
from parameters or INFRA_CI_VEGREHAJTO / INFRA_DEPLOY_VEGREHAJTO. Defaults are
neutral worker labels.
"""

from __future__ import annotations

import json
import os

ELOTAG = "EGY AI-mentes parancs:"
ALAP_CI_VEGREHAJTO = "ci-worker"
ALAP_DEPLOY_VEGREHAJTO = "deploy-worker"


def ai_mentes(parancs):
    szoveg = " ".join(str(parancs or "").split())
    return f"{ELOTAG} {szoveg}"


def _darab(ertek):
    szoveg = str(ertek or "").strip()
    if not szoveg or any(kar.isspace() for kar in szoveg):
        return ""
    return szoveg


def _szerep(ertek, kornyezet, alap):
    if ertek is not None and str(ertek).strip():
        darab = _darab(ertek)
        if darab:
            return darab
    nyers = os.environ.get(kornyezet)
    darab = _darab(nyers)
    return darab or alap


def ci_vegrehajto(ertek=None):
    """Return the CI executor role from argument, env, or the neutral default."""
    return _szerep(ertek, "INFRA_CI_VEGREHAJTO", ALAP_CI_VEGREHAJTO)


def deploy_vegrehajto(ertek=None):
    """Return the deploy executor role from argument, env, or the neutral default."""
    return _szerep(ertek, "INFRA_DEPLOY_VEGREHAJTO", ALAP_DEPLOY_VEGREHAJTO)


def _parancs(tipus, ki, ai, *, cim="", jegy="", repo="", pr="", fiok=""):
    parancs = f"felugyelo munka-felvesz --tipus {tipus}"
    cim_ertek = _darab(cim)
    if cim_ertek:
        parancs += f" --cim {cim_ertek}"
    for kapcsolo, ertek in (
        ("jegy", jegy),
        ("repo", repo),
        ("pr", pr),
        ("fiok", fiok),
    ):
        darab = _darab(ertek)
        if darab:
            parancs += f" --{kapcsolo} {darab}"
    return (
        f"{parancs} --ki-vegzi {ki} --ai-osztaly {ai} --hatarido-perc 30"
    )


def ci_parancs(*, jegy="", repo="", pr="", fiok="", ki=None):
    cim = f"CI-{_darab(jegy)}" if _darab(jegy) else "CI"
    return _parancs(
        "ci",
        ci_vegrehajto(ki),
        "ai-mentes",
        cim=cim,
        jegy=jegy,
        repo=repo,
        pr=pr,
        fiok=fiok,
    )


def merge_parancs(*, jegy="", repo="", pr="", fiok="", ki=None):
    cim = f"merge-{_darab(jegy)}" if _darab(jegy) else "merge"
    return _parancs(
        "merge",
        deploy_vegrehajto(ki),
        "ai-mentes",
        cim=cim,
        jegy=jegy,
        repo=repo,
        pr=pr,
        fiok=fiok,
    )


def deploy_parancs(*, jegy="", repo="", pr="", fiok="", ki=None):
    cim = f"deploy-{_darab(jegy)}" if _darab(jegy) else "deploy"
    return _parancs(
        "deploy",
        deploy_vegrehajto(ki),
        "ai-mentes",
        cim=cim,
        jegy=jegy,
        repo=repo,
        pr=pr,
        fiok=fiok,
    )


def projekt_kesz_parancs(nev, bot):
    return f"felugyelo projekt-kesz --nev {_darab(nev) or nev} --bot {_darab(bot) or bot}"


def skip_deploy_parancs(jegy, ok="csak doksi"):
    indok = " ".join(str(ok or "csak doksi").split())
    return (
        f'felugyelo munka-skip-szakasz --jegy {_darab(jegy) or jegy} '
        f'--szakasz deploy --ok "{indok}"'
    )


def gap_elotag(szakasz, jegy):
    """MERGE, CI és deploy résnél a következő egy parancs. Más szakasznál üres."""
    sz = str(szakasz or "").upper()
    if sz in ("PR_CI", "CI"):
        return ai_mentes(ci_parancs(jegy=jegy))
    if sz == "MERGE":
        return ai_mentes(merge_parancs(jegy=jegy))
    if sz == "DEPLOY" or sz.endswith("_DEPLOY"):
        return ai_mentes(deploy_parancs(jegy=jegy))
    return ""


def vege_teendo(job, fajta):
    """CI vége után merge-felvétel, merge vége után deploy-felvétel."""
    try:
        meta = json.loads((job or {}).get("meta_json") or "{}")
    except (json.JSONDecodeError, TypeError):
        meta = {}
    if not isinstance(meta, dict):
        meta = {}
    jegy = (job or {}).get("jegy_id") or ""
    repo = meta.get("repo") or meta.get("ci_repo") or ""
    pr = meta.get("pr") or meta.get("ci_pr") or ""
    fiok = (job or {}).get("fiok") or meta.get("fiok") or ""
    if str(fajta or "") == "ci":
        return ai_mentes(merge_parancs(jegy=jegy, repo=repo, pr=pr, fiok=fiok))
    if str(fajta or "") == "merge":
        return ai_mentes(deploy_parancs(jegy=jegy, repo=repo, pr=pr, fiok=fiok))
    return ""
