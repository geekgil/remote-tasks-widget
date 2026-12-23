"""Testes para carregamento, validação e proteções de config.json."""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
import tempfile

import pytest

from phonebox_tasks.config import (
    ConfigError,
    ENV_CONFIG_VAR,
    load_config,
    resolve_config_path,
    save_category_order,
)


@pytest.fixture()
def safe_dir() -> Path:
    """Diretório temporário fora de /tmp para testar caminhos válidos."""
    base = Path(os.environ.get("XDG_RUNTIME_DIR") or (Path.home() / ".cache"))
    base.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="phonebox-tasks-test-", dir=base) as tmp:
        d = Path(tmp)
        os.chmod(d, 0o700)
        yield d


def _write_json(path: Path, data: dict, mode: int = 0o600) -> Path:
    path.write_text(json.dumps(data), encoding="utf-8")
    os.chmod(path, mode)
    return path


def test_load_valid_config_via_env_and_defaults(safe_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cfg_file = _write_json(safe_dir / "config.json", {"state_dir": str(safe_dir / "state")})
    monkeypatch.setenv(ENV_CONFIG_VAR, str(cfg_file))

    cfg = load_config()

    assert cfg.config_path == cfg_file
    assert cfg.phonebox.host == "127.0.0.1"
    assert cfg.phonebox.port == 8765
    assert cfg.phonebox.push_key == "minhas_tarefas"
    assert cfg.sync.interval_s == 120
    assert cfg.sync.max_items == 50
    assert cfg.azure.projects == ()
    assert cfg.azure.include_work_item_types == ("Task", "Deliverable", "Bug")
    assert cfg.azure.exclude_states == ("Closed", "Done", "Removed")
    assert cfg.azure.default_complete_state == "Closed"
    assert cfg.google.lists == ("*",)
    assert cfg.notifications.enabled is True
    assert cfg.notifications.auth_cooldown_s == 21600
    assert cfg.notifications.wake is True
    assert cfg.notifications.sound is True
    assert cfg.notifications.vibrate is True
    assert cfg.notifications.seconds == 12
    assert cfg.category_order == {}


def test_explicit_flag_overrides_env_and_xdg(safe_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(safe_dir / "xdg"))
    monkeypatch.setenv(ENV_CONFIG_VAR, str(safe_dir / "env.json"))
    explicit = safe_dir / "flag.json"
    assert resolve_config_path(explicit) == explicit
    assert resolve_config_path(None) == safe_dir / "env.json"
    monkeypatch.delenv(ENV_CONFIG_VAR)
    assert resolve_config_path(None) == safe_dir / "xdg" / "phonebox-tasks" / "config.json"


@pytest.mark.parametrize(
    "payload",
    [
        {"state_dir": "/tmp/phonebox-state"},
        {"google": {"token_path": "/tmp/token.json"}},
        {"google": {"credentials_path": "/tmp/credentials.json"}},
    ],
)
def test_rejects_paths_under_tmp(safe_dir: Path, payload: dict) -> None:
    cfg_file = _write_json(safe_dir / "config.json", payload)
    with pytest.raises(ConfigError, match="/tmp"):
        load_config(cfg_file)


def test_rejects_config_itself_under_tmp(tmp_path: Path) -> None:
    cfg_file = _write_json(tmp_path / "config.json", {})
    with pytest.raises(ConfigError, match="/tmp"):
        load_config(cfg_file)


def test_rejects_symlink_pointing_to_tmp(safe_dir: Path, tmp_path: Path) -> None:
    link_state = safe_dir / "state-link"
    link_state.symlink_to(tmp_path)
    cfg_file = _write_json(safe_dir / "config.json", {"state_dir": str(link_state)})
    with pytest.raises(ConfigError, match="/tmp"):
        load_config(cfg_file)


def test_warns_on_insecure_permissions_without_leaking_secret(
    safe_dir: Path, caplog: pytest.LogCaptureFixture
) -> None:
    secret_marker = "SUPER_SECRET_CLIENT_VALUE_999"
    cred_file = _write_json(
        safe_dir / "credentials.json",
        {"installed": {"client_secret": secret_marker}},
        mode=0o644,
    )
    cfg_file = _write_json(
        safe_dir / "config.json",
        {
            "state_dir": str(safe_dir / "state"),
            "google": {"credentials_path": str(cred_file)},
        },
        mode=0o600,
    )
    logger = logging.getLogger("test.config.perm")
    with caplog.at_level(logging.WARNING, logger="test.config.perm"):
        load_config(cfg_file, logger=logger)

    assert any("Permissão insegura" in rec.getMessage() and "credentials.json" in rec.getMessage() for rec in caplog.records)
    assert all(secret_marker not in rec.getMessage() for rec in caplog.records)


@pytest.mark.parametrize(
    "bad_payload",
    [
        {"sync": {"interval_s": 59}},
        {"sync": {"interval_s": True}},
        {"sync": {"max_items": 0}},
        {"sync": {"max_items": 201}},
        {"phonebox": {"push_key": ""}},
        {"phonebox": {"push_key": "chave com espaço"}},
        {"phonebox": {"push_key": "a" * 65}},
        {"phonebox": {"port": 0}},
        {"phonebox": {"port": 70000}},
        {"phonebox": {"host": ""}},
        {"phonebox": {"host": "   "}},
        {"azure": {"default_complete_state": ""}},
        {"azure": {"cli_path": "  "}},
        {"google": {"token_path": ""}},
        {"google": {"credentials_path": "   "}},
        {"notifications": {"seconds": 0}},
    ],
)
def test_schema_boundary_validation(safe_dir: Path, bad_payload: dict) -> None:
    bad_payload = {**bad_payload, "state_dir": str(safe_dir / "state")}
    cfg_file = _write_json(safe_dir / "config.json", bad_payload)
    with pytest.raises(ConfigError):
        load_config(cfg_file)


def test_rejects_empty_state_dir(safe_dir: Path) -> None:
    cfg_file = _write_json(safe_dir / "config.json", {"state_dir": ""})
    with pytest.raises(ConfigError, match="state_dir"):
        load_config(cfg_file)


def test_schema_exact_valid_boundaries(safe_dir: Path) -> None:
    cfg_file = _write_json(
        safe_dir / "config.json",
        {
            "state_dir": str(safe_dir / "state"),
            "sync": {"interval_s": 60, "max_items": 200},
            "phonebox": {"push_key": "A_b-1.z" * 9},  # 63 chars
        },
    )
    cfg = load_config(cfg_file)
    assert cfg.sync.interval_s == 60
    assert cfg.sync.max_items == 200


def test_load_and_validate_category_order(safe_dir: Path) -> None:
    cfg_file = _write_json(
        safe_dir / "config.json",
        {
            "state_dir": str(safe_dir / "state"),
            "category_order": {
                "google": ["Casa", "Estudos"],
                "azure": ["Deliverable B", "Deliverable A"],
            },
        },
    )
    cfg = load_config(cfg_file)
    assert cfg.category_order == {
        "google": ("Casa", "Estudos"),
        "azure": ("Deliverable B", "Deliverable A"),
    }


@pytest.mark.parametrize(
    "bad_cat",
    [
        ["not-a-dict"],
        {"jira": ["A"]},
        {"google": "not-a-list"},
        {"azure": [123]},
    ],
)
def test_rejects_invalid_category_order(safe_dir: Path, bad_cat: object) -> None:
    cfg_file = _write_json(
        safe_dir / "config.json",
        {"state_dir": str(safe_dir / "state"), "category_order": bad_cat},
    )
    with pytest.raises(ConfigError):
        load_config(cfg_file)


def test_save_category_order_atomic_0600_preserves_other_keys(safe_dir: Path, tmp_path: Path) -> None:
    import stat

    cfg_file = _write_json(
        safe_dir / "config.json",
        {
            "state_dir": str(safe_dir / "state"),
            "phonebox": {"port": 9999},
            "category_order": {"azure": ["D1", "D2"]},
        },
        mode=0o600,
    )

    save_category_order(cfg_file, "google", ["Casa", "Pessoal"])

    assert stat.S_IMODE(cfg_file.stat().st_mode) == 0o600
    saved = json.loads(cfg_file.read_text(encoding="utf-8"))
    assert saved["phonebox"] == {"port": 9999}
    assert saved["category_order"] == {
        "azure": ["D1", "D2"],
        "google": ["Casa", "Pessoal"],
    }

    with pytest.raises(ConfigError):
        save_category_order(cfg_file, "invalid", ["A"])
    with pytest.raises(ConfigError, match="/tmp"):
        save_category_order(tmp_path / "config.json", "google", ["A"])
