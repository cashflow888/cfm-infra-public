"""Unit tests for public felugyelo wave-1 core modules."""

from __future__ import annotations

import json
import logging
import sqlite3
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from felugyelo import config, hb_ok, ido, kezi, kor_hatar, logutil  # noqa: E402

SHARD = ROOT / "scripts" / "ci_pytest_shard.py"
EXAMPLE = ROOT / "felugyelo" / "config.example.json"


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


def _load_shard():
    import importlib.util

    spec = importlib.util.spec_from_file_location("ci_pytest_shard", SHARD)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# --- ido ---


def test_parse_z_accepts_z_and_offset():
    zulu = ido.parse_z("2026-12-21T12:00:00Z")
    offset = ido.parse_z("2026-12-21T14:00:00+02:00")
    naive = ido.parse_z("2026-12-21T12:00:00")
    assert zulu == datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)
    assert offset == zulu
    assert naive == zulu


def test_parse_z_double_z_and_invalid():
    parsed = ido.parse_z("2026-12-21T12:00:00ZZ")
    assert parsed == datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)
    assert ido.parse_z("") is None
    assert ido.parse_z(None) is None
    assert ido.parse_z("not-a-timestamp") is None


def test_utc_now_iso_is_zulu_and_roundtrips():
    stamp = ido.utc_now_iso()
    assert stamp.endswith("Z")
    parsed = ido.parse_z(stamp)
    assert parsed is not None
    assert parsed.tzinfo == timezone.utc
    delta = abs((datetime.now(timezone.utc) - parsed).total_seconds())
    assert delta < 5


# --- kor_hatar ---


def test_kor_hatar_defaults():
    assert kor_hatar.HATAR_SEC == 210
    assert kor_hatar.SZOLGALTATAS_SEC == 240
    assert kor_hatar.hatar_sec() == 210
    assert kor_hatar.szolgaltatas_sec() == 240
    assert kor_hatar.deploy_sec() == 90
    assert kor_hatar.meres_sec() == 30
    assert kor_hatar.fetch_sec() == 20
    assert kor_hatar.merge_sec() == 70
    assert kor_hatar.kor_belefer(210) is True
    assert kor_hatar.kor_belefer(211) is False


def test_kor_hatar_env_override(monkeypatch):
    monkeypatch.setenv("FELUGYELO_HATAR_SEC", "180")
    monkeypatch.setenv("FELUGYELO_DEPLOY_SEC", "45")
    assert kor_hatar.hatar_sec() == 180
    assert kor_hatar.deploy_sec() == 45
    assert kor_hatar.kor_belefer(180) is True
    assert kor_hatar.kor_belefer(181) is False


def test_kor_hatar_invalid_env_keeps_default(monkeypatch):
    monkeypatch.setenv("FELUGYELO_HATAR_SEC", "nope")
    monkeypatch.setenv("FELUGYELO_FETCH_SEC", "0")
    assert kor_hatar.hatar_sec() == 210
    assert kor_hatar.fetch_sec() == 20
    with pytest.raises(KeyError):
        kor_hatar.kuszob("unknown")


# --- hb_ok ---


def test_osztaly_post_classes():
    assert hb_ok.osztaly_post(503, 0, "") == "szerver"
    assert hb_ok.osztaly_post(401, 0, "") == "auth"
    assert hb_ok.osztaly_post(403, 0, "") == "auth"
    assert hb_ok.osztaly_post(None, 124, "timeout") == "halozat"
    assert hb_ok.osztaly_post("na", 1, "network down") == "halozat"
    assert hb_ok.osztaly_post(200, 0, "unauthorized token") == "auth"


def test_kieses_ok_classes():
    assert hb_ok.kieses_ok({"hb_loop_alive": False}, "hb stale") == "loop"
    assert hb_ok.kieses_ok({"hb_loop_alive": True, "hb_fail_ok": "auth"}, "") == "auth"
    assert hb_ok.kieses_ok({"hb_loop_alive": True, "hb_fail_ok": "szerver"}, "") == "szerver"
    assert hb_ok.kieses_ok({"hb_loop_alive": True}, "nincs hb") == "halozat"
    assert hb_ok.kieses_ok({}, "nincs hb") == "loop"
    assert hb_ok.kieses_ok({}, "auth failed") == "auth"
    assert hb_ok.kieses_ok({}, "http 5xx") == "szerver"
    assert hb_ok.kieses_ok({"hb_loop_alive": True}, "hb stale") == "halozat"


# --- kezi ---


def test_kezi_jelzes_and_dedup():
    conn = _sqlite()
    log = logging.getLogger("kezi-test")
    assert kezi.jelzes(conn, "kezi", "ablak", log=log) == 1
    row = conn.execute("SELECT ts, detail, action FROM rules_log").fetchone()
    assert row[1] == "kezi ablak"
    assert row[2] == "szabaly_sertes"
    assert ido.parse_z(row[0]) is not None
    assert kezi.mar_jelezve(conn, "kezi ablak") is True
    assert kezi.mar_jelezve(conn, "masik") is False


def test_kezi_time_window_dedup():
    conn = _sqlite()
    regi = (datetime.now(timezone.utc) - timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
    conn.execute(
        "INSERT INTO rules_log(ts,rule_id,severity,action,detail) VALUES(?,?,?,?,?)",
        (regi, "kezi", "WARN", "szabaly_sertes", "regi jel"),
    )
    conn.commit()
    assert kezi.mar_jelezve(conn, "regi jel") is True
    assert kezi.mar_jelezve(conn, "regi jel", ablak_sec=60) is False
    most = ido.utc_now_iso()
    conn.execute(
        "INSERT INTO rules_log(ts,rule_id,severity,action,detail) VALUES(?,?,?,?,?)",
        (most, "kezi", "WARN", "szabaly_sertes", "friss jel"),
    )
    conn.commit()
    assert kezi.mar_jelezve(conn, "friss jel", ablak_sec=120) is True


def test_kezi_jelzes_returns_zero_on_db_error():
    conn = sqlite3.connect(":memory:")
    assert kezi.jelzes(conn, "kezi", "nincs tabla") == 0


# --- config ---


def test_example_config_is_valid_and_public():
    adat = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    assert adat["data_dir"] == "./data"
    assert adat["api_token"] == "ENV:API_TOKEN"
    blob = EXAMPLE.read_text(encoding="utf-8")
    assert "example.invalid" in blob
    for tiltott in ("/var/lib/", "/home/", "192.168.", "10.0.", ".botposta-"):
        assert tiltott not in blob


def test_load_config_explicit_path(tmp_path, monkeypatch):
    monkeypatch.delenv("INFRA_CONFIG_PATH", raising=False)
    monkeypatch.delenv("FELUGYELO_CONFIG", raising=False)
    monkeypatch.delenv("INFRA_DATA_DIR", raising=False)
    cfg_path = tmp_path / "cfg.json"
    cfg_path.write_text(json.dumps({"data_dir": str(tmp_path / "adat")}), encoding="utf-8")
    cfg = config.load_config(cfg_path)
    assert cfg["data_dir"] == str(tmp_path / "adat")
    assert cfg["_config_path"] == str(cfg_path)


def test_load_config_env_paths(tmp_path, monkeypatch):
    infra_cfg = tmp_path / "infra.json"
    fel_cfg = tmp_path / "fel.json"
    infra_cfg.write_text(json.dumps({"data_dir": str(tmp_path / "infra-data")}), encoding="utf-8")
    fel_cfg.write_text(json.dumps({"data_dir": str(tmp_path / "fel-data")}), encoding="utf-8")
    monkeypatch.setenv("INFRA_CONFIG_PATH", str(infra_cfg))
    monkeypatch.setenv("FELUGYELO_CONFIG", str(fel_cfg))
    monkeypatch.delenv("INFRA_DATA_DIR", raising=False)
    cfg = config.load_config()
    assert cfg["data_dir"] == str(tmp_path / "infra-data")

    monkeypatch.delenv("INFRA_CONFIG_PATH", raising=False)
    cfg = config.load_config()
    assert cfg["data_dir"] == str(tmp_path / "fel-data")


def test_data_dir_and_ensure_layout(tmp_path, monkeypatch):
    monkeypatch.delenv("INFRA_DATA_DIR", raising=False)
    cfg = {"data_dir": str(tmp_path / "store")}
    assert config.data_dir(cfg) == tmp_path / "store"
    db = config.ensure_layout(cfg)
    assert db == tmp_path / "store" / "felugyelo.db"
    assert (tmp_path / "store" / "state").is_dir()
    assert (tmp_path / "store" / "logs").is_dir()
    assert (tmp_path / "store" / "public").is_dir()

    monkeypatch.setenv("INFRA_DATA_DIR", str(tmp_path / "env-data"))
    assert config.data_dir(cfg) == tmp_path / "env-data"
    db = config.ensure_layout()
    assert db == tmp_path / "env-data" / "felugyelo.db"


def test_load_config_default_data_dir(monkeypatch):
    monkeypatch.delenv("INFRA_CONFIG_PATH", raising=False)
    monkeypatch.delenv("FELUGYELO_CONFIG", raising=False)
    monkeypatch.delenv("INFRA_DATA_DIR", raising=False)
    cfg = config.load_config(EXAMPLE)
    assert cfg["data_dir"] == "./data"
    monkeypatch.setenv("INFRA_DATA_DIR", "./tmp-data")
    cfg = config.load_config(EXAMPLE)
    assert cfg["data_dir"] == "./tmp-data"


# --- logutil ---


def _reset_logger():
    log = logging.getLogger("felugyelo")
    for handler in list(log.handlers):
        handler.close()
        log.removeHandler(handler)


def test_setup_logging_writes_file(tmp_path, monkeypatch):
    _reset_logger()
    monkeypatch.delenv("INFRA_LOG_GROUP", raising=False)
    log_file = tmp_path / "logs" / "app.log"
    log = logutil.setup_logging(log_file, level="INFO")
    log.info("hello-wave1")
    for handler in log.handlers:
        handler.flush()
    assert log_file.is_file()
    assert "hello-wave1" in log_file.read_text(encoding="utf-8")
    _reset_logger()


def test_setup_logging_accepts_directory_and_level(tmp_path):
    _reset_logger()
    log = logutil.setup_logging(tmp_path / "logs", level="DEBUG")
    assert log.level == logging.DEBUG
    log.debug("debug-line")
    for handler in log.handlers:
        handler.flush()
    written = (tmp_path / "logs" / "felugyelo.log").read_text(encoding="utf-8")
    assert "debug-line" in written
    _reset_logger()


def test_setup_logging_unknown_group_is_ignored(tmp_path, monkeypatch):
    _reset_logger()
    monkeypatch.setenv("INFRA_LOG_GROUP", "no-such-group-wave1")
    log = logutil.setup_logging(tmp_path / "group.log", group_env="INFRA_LOG_GROUP")
    log.warning("group-skip")
    for handler in log.handlers:
        handler.flush()
    assert (tmp_path / "group.log").is_file()
    _reset_logger()


# --- ci_pytest_shard ---


def test_shard_fajlok_is_deterministic_and_complete():
    shard = _load_shard()
    files = [f"tests/test_{name}.py" for name in ("c", "a", "b", "d", "e")]
    first = shard.shard_fajlok(files, 1, 2)
    second = shard.shard_fajlok(files, 2, 2)
    assert first == shard.shard_fajlok(files, 1, 2)
    assert sorted(first + second) == sorted(files)
    assert set(first).isdisjoint(second)
    with pytest.raises(ValueError):
        shard.shard_fajlok(files, 0, 2)
    with pytest.raises(ValueError):
        shard.shard_fajlok(files, 3, 2)


def test_shard_cli_lists_tmp_path_files(tmp_path):
    tests_dir = tmp_path / "suite"
    tests_dir.mkdir()
    for name in ("test_alpha.py", "test_beta.py", "test_gamma.py", "notes.py"):
        (tests_dir / name).write_text("def test_ok():\n    assert True\n", encoding="utf-8")

    def listed(shard_no):
        result = subprocess.run(
            [
                sys.executable,
                str(SHARD),
                "--shard",
                str(shard_no),
                "--shards",
                "2",
                "--tests-dir",
                str(tests_dir),
                "--list",
            ],
            check=False,
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0, result.stderr
        return [line for line in result.stdout.splitlines() if line]

    one = listed(1)
    two = listed(2)
    assert sorted(one + two) == sorted(
        str(tests_dir / name) for name in ("test_alpha.py", "test_beta.py", "test_gamma.py")
    )
    assert "notes.py" not in "".join(one + two)


def test_shard_cli_runs_selected_files(tmp_path):
    tests_dir = tmp_path / "suite"
    tests_dir.mkdir()
    (tests_dir / "test_one.py").write_text("def test_one():\n    assert True\n", encoding="utf-8")
    (tests_dir / "test_two.py").write_text("def test_two():\n    assert True\n", encoding="utf-8")
    basetemp = tmp_path / "basetemp"
    result = subprocess.run(
        [
            sys.executable,
            str(SHARD),
            "--shard",
            "1",
            "--shards",
            "1",
            "--workers",
            "0",
            "--basetemp",
            str(basetemp),
            "--tests-dir",
            str(tests_dir),
        ],
        check=False,
        capture_output=True,
        text=True,
        cwd=str(ROOT),
    )
    assert result.returncode == 0, result.stdout + result.stderr
