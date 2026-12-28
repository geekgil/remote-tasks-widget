"""Testes unitários de setup_helpers e E2E offline de scripts/install.sh e scripts/uninstall.sh."""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import tempfile

import pytest

from phonebox_tasks import setup_helpers

REPO_ROOT = Path(__file__).resolve().parent.parent
SHORTCUTS_EXAMPLE = REPO_ROOT / "config" / "phonebox-shortcuts.example.json"
SERVICE_TEMPLATE = REPO_ROOT / "systemd" / "phonebox-tasks-sync.service"


@pytest.fixture()
def safe_dir() -> Path:
    base = Path(os.environ.get("XDG_RUNTIME_DIR") or (Path.home() / ".cache"))
    base.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="pb-setup-test-", dir=base) as tmp:
        d = Path(tmp)
        os.chmod(d, 0o700)
        yield d


def _write_fake_bin(bin_dir: Path, name: str, script: str) -> Path:
    bin_dir.mkdir(parents=True, exist_ok=True)
    path = bin_dir / name
    path.write_text(script, encoding="utf-8")
    os.chmod(path, 0o755)
    return path


def _prepare_mini_repo(safe_dir: Path, *, real_venv_symlink: bool = True) -> Path:
    repo = safe_dir / "repo"
    repo.mkdir()
    shutil.copytree(REPO_ROOT / "scripts", repo / "scripts")
    shutil.copytree(REPO_ROOT / "systemd", repo / "systemd")
    shutil.copytree(REPO_ROOT / "config", repo / "config")
    os.symlink(REPO_ROOT / "src", repo / "src")
    if real_venv_symlink:
        os.symlink(REPO_ROOT / ".venv", repo / ".venv")
    else:
        venv_bin = repo / ".venv" / "bin"
        venv_bin.mkdir(parents=True)
        (venv_bin / "python").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    return repo


def _make_env(
    safe_dir: Path,
    *,
    systemd_available: bool = True,
    timer_active: bool = False,
    phonebox_active: bool = True,
    systemctl_log: Path | None = None,
) -> tuple[dict[str, str], Path]:
    bin_dir = safe_dir / "bin"
    log_path = systemctl_log or (safe_dir / "systemctl.log")
    _write_fake_bin(bin_dir, "uv", "#!/bin/sh\nexit 0\n")

    if systemd_available:
        timer_rc = "0" if timer_active else "3"
        pb_rc = "0" if phonebox_active else "3"
        _write_fake_bin(
            bin_dir,
            "systemctl",
            f"""#!/bin/sh
echo "$*" >> "{log_path}"
if [ "$1" = "--user" ] && [ "$2" = "show-environment" ]; then
  exit 0
fi
if [ "$1" = "--user" ] && [ "$2" = "is-active" ] && [ "$4" = "phonebox-tasks-sync.timer" ]; then
  exit {timer_rc}
fi
if [ "$1" = "--user" ] && [ "$2" = "is-active" ] && [ "$4" = "phonebox.service" ]; then
  exit {pb_rc}
fi
exit 0
""",
        )
    else:
        _write_fake_bin(bin_dir, "systemctl", "#!/bin/sh\nexit 1\n")

    xdg_config = safe_dir / "xdg-config"
    xdg_state = safe_dir / "xdg-state"
    xdg_config.mkdir(parents=True, exist_ok=True)
    xdg_state.mkdir(parents=True, exist_ok=True)

    env = {
        "PATH": f"{bin_dir}:{os.environ.get('PATH', '/usr/bin:/bin')}",
        "HOME": str(safe_dir / "home"),
        "XDG_CONFIG_HOME": str(xdg_config),
        "XDG_STATE_HOME": str(xdg_state),
    }
    Path(env["HOME"]).mkdir(parents=True, exist_ok=True)
    return env, log_path


def _write_pb_config(xdg_config: Path, shortcuts: list[dict] | None = None) -> Path:
    pb_dir = xdg_config / "PhoneBox"
    pb_dir.mkdir(parents=True, exist_ok=True)
    os.chmod(pb_dir, 0o755)
    pb_cfg = pb_dir / "config.json"
    data = {
        "port": 8765,
        "theme": "dark",
        "shortcuts": shortcuts if shortcuts is not None else [
            {"id": "meu-atalho", "label": "Meu Atalho", "cmd": "echo", "args": "hi"}
        ],
    }
    pb_cfg.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.chmod(pb_cfg, 0o600)
    return pb_cfg


# --- Testes unitários: setup_helpers.py ---


def test_render_service_handles_special_chars(safe_dir: Path) -> None:
    special_python = "/opt/my app/a|b&c\\d/.venv/bin/python"
    out = safe_dir / "phonebox-tasks-sync.service"
    setup_helpers.render_service(SERVICE_TEMPLATE, special_python, out)

    content = out.read_text(encoding="utf-8")
    assert f'ExecStart="{special_python}" -m phonebox_tasks.cli sync' in content
    assert "__VENV_PYTHON__" not in content
    assert stat.S_IMODE(out.stat().st_mode) == 0o644


def test_is_config_configured_cases(safe_dir: Path) -> None:
    missing = safe_dir / "missing.json"
    assert setup_helpers.is_config_configured(missing) is False

    invalid = safe_dir / "invalid.json"
    invalid.write_text("{bad json", encoding="utf-8")
    assert setup_helpers.is_config_configured(invalid) is False

    placeholder = safe_dir / "placeholder.json"
    shutil.copy(REPO_ROOT / "config" / "config.example.json", placeholder)
    assert setup_helpers.is_config_configured(placeholder) is False

    azure_real = safe_dir / "azure.json"
    data = json.loads(placeholder.read_text(encoding="utf-8"))
    data["azure"]["org_url"] = "https://example-org.visualstudio.com"
    azure_real.write_text(json.dumps(data), encoding="utf-8")
    assert setup_helpers.is_config_configured(azure_real) is True

    google_only = safe_dir / "google_only.json"
    data_gg = {"azure": {"enabled": False}, "google": {"enabled": True}}
    google_only.write_text(json.dumps(data_gg), encoding="utf-8")
    assert setup_helpers.is_config_configured(google_only) is True

    with_token_dir = safe_dir / "with_token"
    with_token_dir.mkdir()
    tok = with_token_dir / "token.json"
    tok.write_text("{}", encoding="utf-8")
    placeholder_with_tok = with_token_dir / "config.json"
    shutil.copy(REPO_ROOT / "config" / "config.example.json", placeholder_with_tok)
    assert setup_helpers.is_config_configured(placeholder_with_tok) is True


def test_install_shortcuts_upsert_backup_permissions_and_idempotency(safe_dir: Path) -> None:
    pb_dir = safe_dir / "PhoneBox"
    pb_dir.mkdir(mode=0o755)
    os.chmod(pb_dir, 0o755)
    pb_cfg = pb_dir / "config.json"
    initial = {
        "port": 8765,
        "shortcuts": [
            {"id": "custom-user", "label": "Custom", "cmd": "true"},
            {
                "id": "abrir-tarefa",
                "label": "Meu Label Custom",
                "icon": "🚀",
                "color": "#111111",
                "cmd": "/old/python",
                "args": "old",
                "toggle": True,
                "value": {"min": 1, "max": 2, "step": 1},
            },
        ],
    }
    pb_cfg.write_text(json.dumps(initial), encoding="utf-8")
    os.chmod(pb_cfg, 0o644)

    status1 = setup_helpers.install_shortcuts(pb_cfg, SHORTCUTS_EXAMPLE, "/new/venv/bin/python")
    assert status1 == "changed"
    assert stat.S_IMODE(pb_cfg.stat().st_mode) == 0o600
    assert stat.S_IMODE((pb_dir / "config.json.bak").stat().st_mode) == 0o600
    assert stat.S_IMODE(pb_dir.stat().st_mode) == 0o755

    saved = json.loads(pb_cfg.read_text(encoding="utf-8"))
    assert saved["port"] == 8765
    by_id = {sc["id"]: sc for sc in saved["shortcuts"]}
    assert set(by_id) == {"custom-user", "abrir-tarefa", "concluir-tarefa", "reordenar-categoria"}
    assert by_id["abrir-tarefa"]["label"] == "Meu Label Custom"
    assert by_id["abrir-tarefa"]["icon"] == "🚀"
    assert by_id["abrir-tarefa"]["color"] == "#111111"
    assert by_id["abrir-tarefa"]["cmd"] == "/new/venv/bin/python"
    assert by_id["abrir-tarefa"]["toggle"] is False
    assert by_id["abrir-tarefa"]["args"] == "-m phonebox_tasks.cli action open {value}"
    assert by_id["abrir-tarefa"]["value"] == {"min": 0, "max": 999999, "step": 1}

    bak = json.loads((pb_dir / "config.json.bak").read_text(encoding="utf-8"))
    assert bak == initial

    status2 = setup_helpers.install_shortcuts(pb_cfg, SHORTCUTS_EXAMPLE, "/new/venv/bin/python")
    assert status2 == "unchanged"


def test_shortcuts_missing_and_invalid_json_do_not_corrupt(safe_dir: Path) -> None:
    missing = safe_dir / "nope.json"
    assert setup_helpers.install_shortcuts(missing, SHORTCUTS_EXAMPLE, "/py") == "missing"
    assert setup_helpers.remove_shortcuts(missing) == "missing"

    bad = safe_dir / "bad.json"
    bad.write_text("{not valid", encoding="utf-8")
    with pytest.raises(ValueError):
        setup_helpers.install_shortcuts(bad, SHORTCUTS_EXAMPLE, "/py")
    with pytest.raises(ValueError):
        setup_helpers.remove_shortcuts(bad)
    assert bad.read_text(encoding="utf-8") == "{not valid"

    non_list = safe_dir / "non_list.json"
    non_list.write_text('{"shortcuts": {}}', encoding="utf-8")
    with pytest.raises(ValueError):
        setup_helpers.install_shortcuts(non_list, SHORTCUTS_EXAMPLE, "/py")
    with pytest.raises(ValueError):
        setup_helpers.remove_shortcuts(non_list)
    assert non_list.read_text(encoding="utf-8") == '{"shortcuts": {}}'


def test_remove_shortcuts_preserves_other_entries_and_is_idempotent(safe_dir: Path) -> None:
    pb_cfg = safe_dir / "config.json"
    pb_cfg.write_text(
        json.dumps(
            {
                "theme": "light",
                "shortcuts": [
                    {"id": "keep-1", "cmd": "a"},
                    {"id": "abrir-tarefa", "cmd": "b"},
                    {"id": "concluir-tarefa", "cmd": "c"},
                    {"id": "reordenar-categoria", "cmd": "d"},
                    {"id": "keep-2", "cmd": "e"},
                ],
            }
        ),
        encoding="utf-8",
    )

    assert setup_helpers.remove_shortcuts(pb_cfg) == "changed"
    assert stat.S_IMODE(pb_cfg.stat().st_mode) == 0o600
    assert stat.S_IMODE((safe_dir / "config.json.bak").stat().st_mode) == 0o600
    saved = json.loads(pb_cfg.read_text(encoding="utf-8"))
    assert saved["theme"] == "light"
    assert [sc["id"] for sc in saved["shortcuts"]] == ["keep-1", "keep-2"]

    assert setup_helpers.remove_shortcuts(pb_cfg) == "unchanged"


# --- Testes E2E: scripts/install.sh e scripts/uninstall.sh ---


def test_install_clean_placeholder_and_reinstall_configured(safe_dir: Path) -> None:
    repo = _prepare_mini_repo(safe_dir, real_venv_symlink=True)
    env, log_path = _make_env(safe_dir, timer_active=False, phonebox_active=True)
    xdg_config = Path(env["XDG_CONFIG_HOME"])
    xdg_state = Path(env["XDG_STATE_HOME"])
    pb_cfg = _write_pb_config(xdg_config)

    # 1) Instalação limpa com placeholder
    res1 = subprocess.run(
        [str(repo / "scripts" / "install.sh")],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res1.returncode == 0, res1.stderr
    cfg_dir = xdg_config / "phonebox-tasks"
    state_dir = xdg_state / "phonebox-tasks"
    cfg_file = cfg_dir / "config.json"
    assert stat.S_IMODE(cfg_dir.stat().st_mode) == 0o700
    assert stat.S_IMODE(state_dir.stat().st_mode) == 0o700
    assert stat.S_IMODE(cfg_file.stat().st_mode) == 0o600

    svc_file = xdg_config / "systemd" / "user" / "phonebox-tasks-sync.service"
    tmr_file = xdg_config / "systemd" / "user" / "phonebox-tasks-sync.timer"
    assert str(repo / ".venv" / "bin" / "python") in svc_file.read_text(encoding="utf-8")
    assert tmr_file.is_file()

    pb_data = json.loads(pb_cfg.read_text(encoding="utf-8"))
    ids = [sc["id"] for sc in pb_data["shortcuts"]]
    assert ids == ["meu-atalho", "abrir-tarefa", "concluir-tarefa", "reordenar-categoria"]

    cmds1 = log_path.read_text(encoding="utf-8").splitlines()
    assert "--user restart phonebox.service" in cmds1
    assert "--user daemon-reload" in cmds1
    assert not any("enable --now phonebox-tasks-sync.timer" in c for c in cmds1)

    # 2) Reinstalação com config já configurado (não deve reiniciar phonebox de novo; ativa timer)
    log_path.write_text("", encoding="utf-8")
    cfg_data = json.loads(cfg_file.read_text(encoding="utf-8"))
    cfg_data["azure"]["org_url"] = "https://example-org.visualstudio.com"
    cfg_file.write_text(json.dumps(cfg_data), encoding="utf-8")
    os.chmod(cfg_file, 0o600)

    res2 = subprocess.run(
        [str(repo / "scripts" / "install.sh")],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res2.returncode == 0, res2.stderr
    assert json.loads(cfg_file.read_text(encoding="utf-8"))["azure"]["org_url"] == "https://example-org.visualstudio.com"
    cmds2 = log_path.read_text(encoding="utf-8").splitlines()
    assert "--user restart phonebox.service" not in cmds2
    assert "--user enable --now phonebox-tasks-sync.timer" in cmds2

    # 3) Reinstalação com timer já ativo deve reiniciar timer
    env_active, log_active = _make_env(safe_dir, timer_active=True, phonebox_active=True, systemctl_log=safe_dir / "active.log")
    res3 = subprocess.run(
        [str(repo / "scripts" / "install.sh")],
        env=env_active,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res3.returncode == 0, res3.stderr
    cmds3 = log_active.read_text(encoding="utf-8").splitlines()
    assert "--user restart phonebox-tasks-sync.timer" in cmds3


def test_install_flags_and_errors(safe_dir: Path) -> None:
    repo = _prepare_mini_repo(safe_dir, real_venv_symlink=True)
    env, log_path = _make_env(safe_dir, timer_active=False, phonebox_active=True)
    xdg_config = Path(env["XDG_CONFIG_HOME"])
    pb_cfg = _write_pb_config(xdg_config)

    assert subprocess.run([str(repo / "scripts" / "install.sh"), "--help"], env=env, capture_output=True).returncode == 0
    assert subprocess.run([str(repo / "scripts" / "uninstall.sh"), "--help"], env=env, capture_output=True).returncode == 0

    bad1 = subprocess.run(
        [str(repo / "scripts" / "install.sh"), "--enable", "--no-enable"],
        env=env,
        capture_output=True,
        text=True,
    )
    assert bad1.returncode == 2
    bad2 = subprocess.run([str(repo / "scripts" / "install.sh"), "--unknown"], env=env, capture_output=True)
    assert bad2.returncode == 2
    bad3 = subprocess.run([str(repo / "scripts" / "uninstall.sh"), "--unknown"], env=env, capture_output=True)
    assert bad3.returncode == 2

    res = subprocess.run(
        [str(repo / "scripts" / "install.sh"), "--enable", "--no-shortcuts"],
        env=env,
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0, res.stderr
    pb_data = json.loads(pb_cfg.read_text(encoding="utf-8"))
    assert [sc["id"] for sc in pb_data["shortcuts"]] == ["meu-atalho"]
    assert "--user enable --now phonebox-tasks-sync.timer" in log_path.read_text(encoding="utf-8").splitlines()

    log_path.write_text("", encoding="utf-8")
    res_no_en = subprocess.run(
        [str(repo / "scripts" / "install.sh"), "--no-enable", "--no-shortcuts"],
        env=env,
        capture_output=True,
        text=True,
    )
    assert res_no_en.returncode == 0, res_no_en.stderr
    assert not any("enable --now" in c for c in log_path.read_text(encoding="utf-8").splitlines())


def test_uninstall_default_preserves_config_and_venv_even_without_venv_or_systemd(safe_dir: Path) -> None:
    repo = _prepare_mini_repo(safe_dir, real_venv_symlink=False)
    env, log_path = _make_env(safe_dir, systemd_available=True, phonebox_active=True)
    xdg_config = Path(env["XDG_CONFIG_HOME"])
    xdg_state = Path(env["XDG_STATE_HOME"])

    cfg_dir = xdg_config / "phonebox-tasks"
    state_dir = xdg_state / "phonebox-tasks"
    unit_dir = xdg_config / "systemd" / "user"
    cfg_dir.mkdir(parents=True)
    state_dir.mkdir(parents=True)
    unit_dir.mkdir(parents=True)
    (cfg_dir / "config.json").write_text("{}", encoding="utf-8")
    (state_dir / "state.json").write_text("{}", encoding="utf-8")
    (unit_dir / "phonebox-tasks-sync.service").write_text("[Unit]\n", encoding="utf-8")
    (unit_dir / "phonebox-tasks-sync.timer").write_text("[Unit]\n", encoding="utf-8")

    pb_cfg = _write_pb_config(
        xdg_config,
        shortcuts=[
            {"id": "meu-atalho", "cmd": "echo"},
            {"id": "abrir-tarefa", "cmd": "/py"},
            {"id": "concluir-tarefa", "cmd": "/py"},
            {"id": "reordenar-categoria", "cmd": "/py"},
        ],
    )

    # Remove .venv para provar que uninstall não depende dela
    shutil.rmtree(repo / ".venv")

    res = subprocess.run(
        [str(repo / "scripts" / "uninstall.sh"), "--yes"],
        env=env,
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0, res.stderr
    assert not (unit_dir / "phonebox-tasks-sync.service").exists()
    assert not (unit_dir / "phonebox-tasks-sync.timer").exists()
    assert not state_dir.exists()
    assert cfg_dir.exists()
    assert [sc["id"] for sc in json.loads(pb_cfg.read_text(encoding="utf-8"))["shortcuts"]] == ["meu-atalho"]
    cmds = log_path.read_text(encoding="utf-8").splitlines()
    assert "--user disable --now phonebox-tasks-sync.timer" in cmds
    assert "--user restart phonebox.service" in cmds

    # Sem systemd --user também deve terminar com sucesso e limpar arquivos
    env_no_sd, _ = _make_env(safe_dir / "nosd", systemd_available=False)
    xdg_config2 = Path(env_no_sd["XDG_CONFIG_HOME"])
    xdg_state2 = Path(env_no_sd["XDG_STATE_HOME"])
    (xdg_config2 / "systemd" / "user").mkdir(parents=True)
    (xdg_config2 / "systemd" / "user" / "phonebox-tasks-sync.service").write_text("[Unit]\n", encoding="utf-8")
    (xdg_config2 / "systemd" / "user" / "phonebox-tasks-sync.timer").write_text("[Unit]\n", encoding="utf-8")
    (xdg_state2 / "phonebox-tasks").mkdir(parents=True)
    pb_cfg2 = _write_pb_config(xdg_config2, shortcuts=[{"id": "abrir-tarefa", "cmd": "/py"}])

    res2 = subprocess.run(
        [str(repo / "scripts" / "uninstall.sh")],
        env=env_no_sd,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
    )
    assert res2.returncode == 0, res2.stderr
    assert not (xdg_config2 / "systemd" / "user" / "phonebox-tasks-sync.service").exists()
    assert not (xdg_state2 / "phonebox-tasks").exists()
    assert json.loads(pb_cfg2.read_text(encoding="utf-8"))["shortcuts"] == []


def test_uninstall_purge_yes_removes_config_and_venv(safe_dir: Path) -> None:
    repo = _prepare_mini_repo(safe_dir, real_venv_symlink=False)
    env, _ = _make_env(safe_dir, systemd_available=False)
    xdg_config = Path(env["XDG_CONFIG_HOME"])
    xdg_state = Path(env["XDG_STATE_HOME"])

    cfg_dir = xdg_config / "phonebox-tasks"
    state_dir = xdg_state / "phonebox-tasks"
    cfg_dir.mkdir(parents=True)
    state_dir.mkdir(parents=True)
    (cfg_dir / "token.json").write_text("{}", encoding="utf-8")
    assert (repo / ".venv").is_dir()

    res = subprocess.run(
        [str(repo / "scripts" / "uninstall.sh"), "--purge", "--yes"],
        env=env,
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0, res.stderr
    assert not state_dir.exists()
    assert not cfg_dir.exists()
    assert not (repo / ".venv").exists()
