"""Testes da CLI (`doctor`, `auth google`, `sync`, `action`) e templates E04."""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import stat
import tempfile
import urllib.error

import pytest

from phonebox_tasks import cli
from phonebox_tasks.config import load_config

REPO_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture()
def safe_dir() -> Path:
    base = Path(os.environ.get("XDG_RUNTIME_DIR") or (Path.home() / ".cache"))
    base.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="pb-cli-test-", dir=base) as tmp:
        d = Path(tmp)
        os.chmod(d, 0o700)
        yield d


class _FakeOkResp:
    def read(self) -> bytes:
        return b'{"version":1,"items":{}}'

    def __enter__(self) -> "_FakeOkResp":
        return self

    def __exit__(self, *args) -> None:
        return None


def test_config_example_loads_cleanly_without_secrets(safe_dir: Path) -> None:
    example = REPO_ROOT / "config" / "config.example.json"
    cfg_copy = safe_dir / "config.json"
    data = json.loads(example.read_text(encoding="utf-8"))
    data["state_dir"] = str(safe_dir / "state")
    cfg_copy.write_text(json.dumps(data), encoding="utf-8")
    os.chmod(cfg_copy, 0o600)

    cfg = load_config(cfg_copy)
    assert cfg.phonebox.port == 8765
    assert cfg.phonebox.push_key == "minhas_tarefas"
    assert cfg.azure.default_complete_state == "Closed"
    assert cfg.azure.include_work_item_types == ("Task", "Deliverable", "Bug")
    assert cfg.google.lists == ("*",)
    assert cfg.notifications.enabled is True


def test_phonebox_shortcuts_example_matches_phonebox_rules() -> None:
    shortcuts_path = REPO_ROOT / "config" / "phonebox-shortcuts.example.json"
    shortcuts = json.loads(shortcuts_path.read_text(encoding="utf-8"))
    assert isinstance(shortcuts, list)
    ids = {sc["id"] for sc in shortcuts}
    assert ids == {"abrir-tarefa", "concluir-tarefa", "reordenar-categoria"}

    for sc in shortcuts:
        assert re.fullmatch(r"[a-z0-9-]+", sc["id"])
        assert " " not in sc["cmd"]
        assert "{value}" not in sc["cmd"]
        assert "{value}" in sc["args"].split()
        assert '"{value}"' not in sc["args"]
        assert sc["toggle"] is False
        assert sc["value"] == {"min": 0, "max": 999999, "step": 1}


def test_systemd_templates_have_required_directives() -> None:
    service = (REPO_ROOT / "systemd" / "phonebox-tasks-sync.service").read_text(encoding="utf-8")
    timer = (REPO_ROOT / "systemd" / "phonebox-tasks-sync.timer").read_text(encoding="utf-8")

    assert "Type=oneshot" in service
    assert "Environment=PATH=" in service
    assert "TimeoutStartSec=45s" in service
    assert "__VENV_PYTHON__" in service

    assert "OnActiveSec=15s" in timer
    assert "OnUnitActiveSec=2min" in timer
    assert "Persistent=true" in timer
    assert "AccuracySec=15s" in timer


def test_doctor_reports_exact_failures_without_leaking_secrets(safe_dir: Path) -> None:
    secret_marker = "TOP_SECRET_OAUTH_TOKEN_XYZ"
    cred = safe_dir / "credentials.json"
    cred.write_text(json.dumps({"installed": {"client_secret": secret_marker}}), encoding="utf-8")
    os.chmod(cred, 0o644)

    tok = safe_dir / "token.json"
    tok.write_text(json.dumps({"refresh_token": secret_marker}), encoding="utf-8")
    os.chmod(tok, 0o644)

    cfg_file = safe_dir / "config.json"
    cfg_file.write_text(
        json.dumps(
            {
                "state_dir": str(safe_dir / "state"),
                "google": {"credentials_path": str(cred), "token_path": str(tok)},
            }
        ),
        encoding="utf-8",
    )
    os.chmod(cfg_file, 0o600)

    pb_cfg = safe_dir / "pb_config.json"
    pb_cfg.write_text(json.dumps({"shortcuts": []}), encoding="utf-8")

    def offline_opener(req, timeout=None):
        raise urllib.error.URLError(ConnectionRefusedError("refused"))

    checks = cli.run_doctor(
        config_path=str(cfg_file),
        phonebox_config_path=pb_cfg,
        opener=offline_opener,
        which_fn=lambda name: "/usr/bin/az" if name == "az" else None,
        env={"PATH": "/usr/bin"},
    )
    by_name = {c.name: c for c in checks}

    assert by_name["google_credentials"].status == "FAIL"
    assert by_name["google_token"].status == "FAIL"
    assert by_name["graphical_session"].status == "FAIL"
    assert "DISPLAY/WAYLAND_DISPLAY" in by_name["graphical_session"].detail
    assert by_name["phonebox_api"].status == "FAIL"
    assert by_name["phonebox_shortcuts"].status == "FAIL"
    for c in checks:
        assert secret_marker not in c.detail


def test_doctor_passes_when_environment_is_healthy(safe_dir: Path) -> None:
    cred = safe_dir / "credentials.json"
    cred.write_text("{}", encoding="utf-8")
    os.chmod(cred, 0o600)

    tok = safe_dir / "token.json"
    tok.write_text("{}", encoding="utf-8")
    os.chmod(tok, 0o600)

    state_dir = safe_dir / "state"
    state_dir.mkdir(mode=0o700)
    os.chmod(state_dir, 0o700)

    cfg_file = safe_dir / "config.json"
    cfg_file.write_text(
        json.dumps(
            {
                "state_dir": str(state_dir),
                "google": {"credentials_path": str(cred), "token_path": str(tok)},
            }
        ),
        encoding="utf-8",
    )
    os.chmod(cfg_file, 0o600)

    shortcuts = json.loads(
        (REPO_ROOT / "config" / "phonebox-shortcuts.example.json").read_text(encoding="utf-8")
    )
    pb_cfg = safe_dir / "pb_config.json"
    pb_cfg.write_text(json.dumps({"shortcuts": shortcuts}), encoding="utf-8")

    checks = cli.run_doctor(
        config_path=str(cfg_file),
        phonebox_config_path=pb_cfg,
        opener=lambda req, timeout=None: _FakeOkResp(),
        which_fn=lambda name: f"/usr/bin/{name}",
        env={
            "WAYLAND_DISPLAY": "wayland-1",
            "DBUS_SESSION_BUS_ADDRESS": "unix:path=/run/user/1000/bus",
            "PATH": "/usr/bin",
        },
    )
    assert all(c.status in ("OK", "WARN") for c in checks)
    by_name = {c.name: c for c in checks}
    assert by_name["phonebox_shortcuts"].status == "OK"


def test_doctor_warns_without_failing_when_reorder_shortcut_missing_or_malformed(safe_dir: Path) -> None:
    shortcuts = json.loads(
        (REPO_ROOT / "config" / "phonebox-shortcuts.example.json").read_text(encoding="utf-8")
    )
    only_required = [sc for sc in shortcuts if sc["id"] != "reordenar-categoria"]
    pb_cfg = safe_dir / "pb_config.json"
    pb_cfg.write_text(json.dumps({"shortcuts": only_required}), encoding="utf-8")

    res_missing = cli._check_phonebox_shortcuts(pb_cfg)
    assert res_missing.status == "WARN"
    assert "reordenar-categoria" in res_missing.detail

    malformed = only_required + [
        {"id": "reordenar-categoria", "cmd": "python -m cli", "args": "reorder {value}", "toggle": False, "value": {"min": 0, "max": 999999, "step": 1}}
    ]
    pb_cfg.write_text(json.dumps({"shortcuts": malformed}), encoding="utf-8")
    res_bad = cli._check_phonebox_shortcuts(pb_cfg)
    assert res_bad.status == "WARN"
    assert "reordenar-categoria" in res_bad.detail


def test_cli_parser_accepts_action_reorder() -> None:
    parser = cli._build_parser()
    args = parser.parse_args(["action", "reorder", "20200"])
    assert args.command == "action"
    assert args.verb == "reorder"
    assert args.seq_id == "20200"


def test_auth_google_writes_token_atomically_with_0600(safe_dir: Path) -> None:
    cred = safe_dir / "credentials.json"
    cred.write_text('{"installed":{}}', encoding="utf-8")
    os.chmod(cred, 0o600)

    tok = safe_dir / "token.json"
    cfg_file = safe_dir / "config.json"
    cfg_file.write_text(
        json.dumps(
            {
                "state_dir": str(safe_dir / "state"),
                "google": {"credentials_path": str(cred), "token_path": str(tok)},
            }
        ),
        encoding="utf-8",
    )
    os.chmod(cfg_file, 0o600)
    cfg = load_config(cfg_file)

    class _FakeCreds:
        def to_json(self) -> str:
            return '{"token":"new-tok","refresh_token":"new-ref"}'

    class _FakeFlow:
        def run_local_server(self, port: int = 0) -> _FakeCreds:
            assert port == 0
            return _FakeCreds()

    saved = cli.run_auth_google(cfg, flow_factory=lambda path, scopes: _FakeFlow())
    assert saved == tok
    assert stat.S_IMODE(tok.stat().st_mode) == 0o600
    assert json.loads(tok.read_text(encoding="utf-8"))["refresh_token"] == "new-ref"


def test_cli_main_doctor_returns_nonzero_on_missing_config(safe_dir: Path) -> None:
    rc = cli.main(["--config", str(safe_dir / "missing.json"), "doctor"])
    assert rc == 1
