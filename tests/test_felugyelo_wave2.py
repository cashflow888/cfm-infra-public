"""Unit tests for public felugyelo wave-2 modules."""

from __future__ import annotations

import json
import re
import sqlite3
import sys
import tomllib
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from felugyelo import jelzes, main_red, ultra_wake  # noqa: E402

EXAMPLE = ROOT / "felugyelo" / "config.example.json"
GITLEAKS = ROOT / ".gitleaks.toml"
T0 = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)
HOST_RULE = "public-repo-internal-hostname"
BOT_RULE = "public-repo-internal-bot-identity"


def _sqlite():
    conn = sqlite3.connect(":memory:")
    conn.execute(
        """CREATE TABLE rules_log(
               id INTEGER PRIMARY KEY,
               ts TEXT,
               rule_id TEXT,
               severity TEXT,
               action TEXT,
               detail TEXT
           )"""
    )
    return conn


def _gitleaks():
    return tomllib.loads(GITLEAKS.read_text(encoding="utf-8"))


def _rule(rule_id):
    for rule in _gitleaks().get("rules") or []:
        if rule.get("id") == rule_id:
            return rule
    raise AssertionError(f"missing gitleaks rule: {rule_id}")


def _host_sample():
    return "vm1.example.invalid"


def _bot_sample():
    return "ROLE1"


_PUBLIC_BOT_WORDS = frozenset(
    {
        "ASSET",
        "BEGIN",
        "BLOCK",
        "ERROR",
        "HIANY",
        "LIMIT",
        "MERGE",
        "WHERE",
        "CONFIG",
        "DEPLOY",
        "ELOTAG",
        "FAILED",
        "GYOKER",
        "INSERT",
        "SELECT",
        "TMPDIR",
        "VALUES",
        "XXXXXX",
        "CHANGELOG",
        "MIGRATION",
        "OSZTALYOK",
    }
)


def _bot_findings(regex, text):
    return [
        match.group(0)
        for match in regex.finditer(text)
        if match.group(0) not in _PUBLIC_BOT_WORDS
    ]


def _public_files():
    kihagy = {".git", "__pycache__", "tests"}
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        if any(resz in kihagy for resz in path.parts):
            continue
        if path.suffix == ".pyc":
            continue
        yield path


# --- jelzes ---


def test_ai_mentes_prefix_collapses_whitespace():
    assert jelzes.ai_mentes("  felugyelo   munka-felvesz  ") == (
        "EGY AI-mentes parancs: felugyelo munka-felvesz"
    )


def test_ci_merge_deploy_default_roles(monkeypatch):
    monkeypatch.delenv("INFRA_CI_VEGREHAJTO", raising=False)
    monkeypatch.delenv("INFRA_DEPLOY_VEGREHAJTO", raising=False)
    ci = jelzes.ci_parancs(jegy="W2-1", repo="example/repo", pr="7", fiok="acct")
    merge = jelzes.merge_parancs(jegy="W2-1")
    deploy = jelzes.deploy_parancs(jegy="W2-1")
    assert ci == (
        "felugyelo munka-felvesz --tipus ci --cim CI-W2-1 --jegy W2-1 "
        "--repo example/repo --pr 7 --fiok acct --ki-vegzi ci-worker "
        "--ai-osztaly ai-mentes --hatarido-perc 30"
    )
    assert "--tipus merge --cim merge-W2-1" in merge
    assert "--ki-vegzi deploy-worker" in merge
    assert "--tipus deploy --cim deploy-W2-1" in deploy
    assert "--ki-vegzi deploy-worker" in deploy
    assert jelzes.ci_parancs() == (
        "felugyelo munka-felvesz --tipus ci --cim CI --ki-vegzi ci-worker "
        "--ai-osztaly ai-mentes --hatarido-perc 30"
    )


def test_executor_roles_env_and_argument_override(monkeypatch):
    monkeypatch.setenv("INFRA_CI_VEGREHAJTO", "ci-alt")
    monkeypatch.setenv("INFRA_DEPLOY_VEGREHAJTO", "deploy-alt")
    assert jelzes.ci_vegrehajto() == "ci-alt"
    assert jelzes.deploy_vegrehajto() == "deploy-alt"
    assert "--ki-vegzi ci-alt" in jelzes.ci_parancs(jegy="W2-2")
    assert "--ki-vegzi deploy-alt" in jelzes.merge_parancs(jegy="W2-2")
    assert "--ki-vegzi deploy-alt" in jelzes.deploy_parancs(jegy="W2-2")
    assert "--ki-vegzi ci-param" in jelzes.ci_parancs(jegy="W2-2", ki="ci-param")
    assert "--ki-vegzi deploy-param" in jelzes.deploy_parancs(
        jegy="W2-2", ki="deploy-param"
    )


def test_invalid_role_env_keeps_neutral_default(monkeypatch):
    monkeypatch.setenv("INFRA_CI_VEGREHAJTO", "ci worker")
    monkeypatch.setenv("INFRA_DEPLOY_VEGREHAJTO", "   ")
    assert jelzes.ci_vegrehajto() == "ci-worker"
    assert jelzes.deploy_vegrehajto() == "deploy-worker"


def test_projekt_kesz_and_skip_commands():
    assert jelzes.projekt_kesz_parancs("demo", "worker-a") == (
        "felugyelo projekt-kesz --nev demo --bot worker-a"
    )
    assert jelzes.skip_deploy_parancs("W2-3") == (
        'felugyelo munka-skip-szakasz --jegy W2-3 --szakasz deploy --ok "csak doksi"'
    )
    assert ' --ok "csak  doksi"' not in jelzes.skip_deploy_parancs("W2-3", "csak  doksi")
    assert jelzes.skip_deploy_parancs("W2-3", "csak  doksi").endswith('--ok "csak doksi"')


def test_gap_elotag_and_vege_teendo(monkeypatch):
    monkeypatch.delenv("INFRA_CI_VEGREHAJTO", raising=False)
    monkeypatch.delenv("INFRA_DEPLOY_VEGREHAJTO", raising=False)
    assert jelzes.gap_elotag("PR_CI", "W2-4").startswith(jelzes.ELOTAG)
    assert "--tipus ci" in jelzes.gap_elotag("CI", "W2-4")
    assert "--tipus merge" in jelzes.gap_elotag("MERGE", "W2-4")
    assert "--tipus deploy" in jelzes.gap_elotag("DEPLOY", "W2-4")
    assert "--tipus deploy" in jelzes.gap_elotag("LAB_DEPLOY", "W2-4")
    assert jelzes.gap_elotag("EGYEB", "W2-4") == ""

    job = {
        "jegy_id": "W2-4",
        "fiok": "acct",
        "meta_json": json.dumps(
            {"repo": "example/repo", "pr": "9", "ci_repo": "ignored/repo"}
        ),
    }
    ci_vege = jelzes.vege_teendo(job, "ci")
    merge_vege = jelzes.vege_teendo(job, "merge")
    assert ci_vege.startswith(jelzes.ELOTAG)
    assert "--tipus merge" in ci_vege
    assert "--repo example/repo --pr 9 --fiok acct" in ci_vege
    assert "--tipus deploy" in merge_vege
    assert jelzes.vege_teendo(job, "egyeb") == ""
    assert jelzes.vege_teendo({"meta_json": "nem-json"}, "ci").startswith(jelzes.ELOTAG)


def test_example_config_stays_public_and_unchanged_from_wave1():
    adat = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    assert adat["data_dir"] == "./data"
    assert adat["api_token"] == "ENV:API_TOKEN"
    assert "ci_vegrehajto" not in adat
    assert "deploy_vegrehajto" not in adat
    blob = EXAMPLE.read_text(encoding="utf-8")
    assert "example.invalid" in blob
    for tiltott in ("/var/lib/", "/home/", "192.168.", "10.0.", ".botposta-"):
        assert tiltott not in blob


# --- main_red ---


def test_main_red_cimke_parancs_and_shell():
    assert main_red.cimke_parancs({}) == "gh pr edit N --add-label main-fix"
    assert main_red.cimke_parancs({"pr": 12}) == "gh pr edit 12 --add-label main-fix"
    assert main_red.shell_kiegeszit(["guard", "example/repo", "12"]) == (
        "gh pr edit 12 --add-label main-fix"
    )
    assert main_red.shell_kiegeszit(["guard"]) == ""


def test_main_red_dontes_paths():
    piros = {"ci": "zold", "main_piros": True, "pr": 8}
    assert main_red.dontes({}, {"ci": "piros", "main_piros": True}) == {
        "dontes": "marad",
        "parancs": "",
        "ok": "ci",
    }
    assert main_red.dontes({}, {"ci": "zold"})["ok"] == "main"
    assert main_red.dontes({}, {**piros, "cim": "main-fix javitas"}) == {
        "dontes": "enged",
        "parancs": "",
        "ok": "cimke",
    }
    assert main_red.dontes({}, {**piros, "labels": [{"name": "revert"}]})["ok"] == "cimke"
    assert main_red.dontes({}, piros, kimenet="MAIN_RED")["dontes"] == "cimke"
    javito = {
        **piros,
        "pr_utak": ["tests/test_example.py"],
        "main_buko": ["FAILED tests/test_example.py::test_one"],
    }
    assert main_red.dontes({}, javito) == {
        "dontes": "enged",
        "parancs": "",
        "ok": "javito",
    }
    idegen = {
        **piros,
        "pr_utak": ["docs/readme.md"],
        "main_buko": ["tests/test_example.py"],
    }
    assert main_red.dontes({}, idegen)["ok"] == "nem_erint"


def test_main_red_hook_and_path_suffix():
    pr = {
        "ci": "zold",
        "main_piros": True,
        "pr": 3,
        "repo": "example/repo",
        "main_run_id": "run-1",
    }
    cfg = {
        "main_red_diff": lambda repo, szam, run: ["pkg/tests/test_example.py"],
        "main_red_buko": lambda repo, szam, run: ["tests/test_example.py"],
    }
    assert main_red.dontes(cfg, pr)["ok"] == "javito"

    def boom(*_args):
        raise RuntimeError("hook failed")

    assert main_red.dontes({"main_red_diff": boom, "main_red_buko": boom}, pr)[
        "dontes"
    ] == "cimke"


# --- ultra_wake ---


def _cfg(tmp_path):
    return {"data_dir": str(tmp_path / "store")}


def test_wake_log_uses_config_data_dir(tmp_path, monkeypatch):
    monkeypatch.delenv("INFRA_DATA_DIR", raising=False)
    monkeypatch.delenv("INFRA_WAKE_KOZOS_CEL", raising=False)
    cfg = _cfg(tmp_path)
    sor = ultra_wake.naplo(
        cfg,
        cel="worker-a",
        ref="ref-1",
        ok="elso",
        forras="supervisor",
        now=T0,
    )
    naplo = tmp_path / "store" / "state" / "wake-naplo.json"
    assert naplo.is_file()
    adat = json.loads(naplo.read_text(encoding="utf-8"))
    assert adat["tetelek"][0]["ref"] == "ref-1"
    assert sor["wake"] is True
    assert ultra_wake.friss(cfg, "worker-a", forras="supervisor", now=T0)["ref"] == "ref-1"


def test_wake_log_honors_infra_data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("INFRA_DATA_DIR", str(tmp_path / "env-data"))
    ultra_wake.naplo(
        {"data_dir": str(tmp_path / "ignored")},
        cel="worker-a",
        ref="ref-env",
        ok="env",
        forras="supervisor",
        now=T0,
    )
    assert (tmp_path / "env-data" / "state" / "wake-naplo.json").is_file()
    assert not (tmp_path / "ignored" / "state" / "wake-naplo.json").exists()


def test_wake_log_default_data_dir(tmp_path, monkeypatch):
    monkeypatch.delenv("INFRA_DATA_DIR", raising=False)
    monkeypatch.delenv("INFRA_CONFIG_PATH", raising=False)
    monkeypatch.delenv("FELUGYELO_CONFIG", raising=False)
    monkeypatch.chdir(tmp_path)
    ultra_wake.naplo(
        None,
        cel="worker-a",
        ref="ref-default",
        ok="alap",
        forras="supervisor",
        now=T0,
    )
    assert (tmp_path / "data" / "state" / "wake-naplo.json").is_file()


def test_wake_window_and_source_match(tmp_path, monkeypatch):
    monkeypatch.delenv("INFRA_DATA_DIR", raising=False)
    monkeypatch.delenv("INFRA_WAKE_KOZOS_CEL", raising=False)
    cfg = _cfg(tmp_path)
    ultra_wake.naplo(
        cfg, cel="worker-a", ref="r1", ok="wake", forras="supervisor", now=T0
    )
    assert ultra_wake.friss(
        cfg, "worker-a", forras="supervisor", now=T0 + timedelta(minutes=9)
    )
    assert (
        ultra_wake.friss(
            cfg, "worker-a", forras="other", now=T0 + timedelta(minutes=1)
        )
        is None
    )
    assert ultra_wake.friss(
        cfg, "worker-a", forras="supervisor", now=T0 + timedelta(minutes=10)
    )
    assert (
        ultra_wake.friss(
            cfg,
            "worker-a",
            forras="supervisor",
            now=T0 + timedelta(minutes=10, seconds=1),
        )
        is None
    )


def test_wake_shared_target_counts_any_source(tmp_path, monkeypatch):
    monkeypatch.delenv("INFRA_DATA_DIR", raising=False)
    monkeypatch.setenv("INFRA_WAKE_KOZOS_CEL", "shared-target")
    cfg = _cfg(tmp_path)
    ultra_wake.naplo(
        cfg,
        cel="shared-target",
        ref="r2",
        ok="wake",
        forras="worker-b",
        now=T0,
    )
    talalt = ultra_wake.friss(
        cfg, "shared-target", forras="supervisor", now=T0 + timedelta(minutes=2)
    )
    assert talalt is not None
    assert talalt["forras"] == "worker-b"
    conn = _sqlite()
    ultra_wake.naplo(
        cfg,
        cel="shared-target",
        ref="r3",
        ok="wake",
        forras="shared-target",
        now=T0,
        conn=conn,
    )
    action = conn.execute("SELECT action FROM rules_log").fetchone()[0]
    assert action == "kozos_wake"


def test_wake_event_dedup_and_filter(tmp_path, monkeypatch):
    monkeypatch.delenv("INFRA_DATA_DIR", raising=False)
    cfg = _cfg(tmp_path)
    ref = "CA-VEGE bc-synth01 example/repo#4"
    ultra_wake.naplo(
        cfg, cel="worker-a", ref=ref, ok="CA-VEGE", forras="supervisor", now=T0
    )
    assert ultra_wake.dupla_ref(cfg, "bc-synth01", "CA-VEGE") is True
    assert ultra_wake.dupla_ref(cfg, "example/repo#4", "CA-VEGE") is True
    assert ultra_wake.dupla_ref(cfg, "bc-other", "CA-VEGE") is False
    maradek = ultra_wake.szur_dupla(
        cfg,
        [
            {"ref": "bc-synth01", "esemeny": "CA-VEGE"},
            {"ref": "bc-new01", "esemeny": "CI-HIANY"},
            {"ref": "bc-new01", "esemeny": "CI-HIANY"},
            {"ref": "plain", "esemeny": "egyeb"},
        ],
    )
    assert [sor["ref"] for sor in maradek] == ["bc-new01", "plain"]


def test_wake_log_trims_and_ignores_corrupt_file(tmp_path, monkeypatch):
    monkeypatch.delenv("INFRA_DATA_DIR", raising=False)
    cfg = _cfg(tmp_path)
    ut = tmp_path / "store" / "state" / "wake-naplo.json"
    ut.parent.mkdir(parents=True)
    ut.write_text("{nem-json", encoding="utf-8")
    ultra_wake.naplo(
        cfg, cel="worker-a", ref="r4", ok="uj", forras="supervisor", wake=False, now=T0
    )
    adat = json.loads(ut.read_text(encoding="utf-8"))
    assert len(adat["tetelek"]) == 1
    assert adat["tetelek"][0]["wake"] is False
    assert ultra_wake.friss(cfg, "worker-a", forras="supervisor", now=T0) is None


# --- gitleaks ---


def test_new_gitleaks_rules_exist_and_keep_tests_allowlist():
    adat = _gitleaks()
    ids = [rule.get("id") for rule in adat.get("rules") or []]
    assert HOST_RULE in ids
    assert BOT_RULE in ids
    assert "rfc1918-ipv4" in ids
    assert "public-repo-personal-email" in ids
    global_paths = (adat.get("allowlist") or {}).get("paths") or []
    assert any("tests/" in item for item in global_paths)
    for rule_id in (HOST_RULE, BOT_RULE):
        allow = []
        for item in _rule(rule_id).get("allowlists") or []:
            allow.extend(item.get("paths") or [])
        assert any("tests/" in item for item in allow)


def test_new_gitleaks_rules_match_runtime_samples_and_spare_public_text():
    host = _rule(HOST_RULE)
    bot = _rule(BOT_RULE)
    host_re = re.compile(host["regex"])
    bot_re = re.compile(bot["regex"])
    host_sample = _host_sample()
    bot_sample = _bot_sample()
    assert host_re.search(f"ssh {host_sample}")
    assert bot_re.search(f"role {bot_sample}")
    assert host_re.search("alias1-box.example.invalid")
    assert bot_re.search("WATCH_TEAM")
    gitleaks_text = GITLEAKS.read_text(encoding="utf-8")
    assert host_re.search(gitleaks_text) is None
    assert _bot_findings(bot_re, gitleaks_text) == []
    for nyilvános in (
        "https://api.example.invalid/health",
        "ubuntu-latest",
        "felugyelo",
        "ci-worker",
        "deploy-worker",
        "example.invalid",
    ):
        assert host_re.search(nyilvános) is None
        assert bot_re.search(nyilvános) is None


def test_repo_stays_clean_under_new_gitleaks_rules():
    host_re = re.compile(_rule(HOST_RULE)["regex"])
    bot_re = re.compile(_rule(BOT_RULE)["regex"])
    for path in _public_files():
        try:
            szoveg = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        assert host_re.search(szoveg) is None, path
        assert _bot_findings(bot_re, szoveg) == [], path
