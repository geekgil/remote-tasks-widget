"""Entrypoint único da CLI `phonebox-tasks` (`sync`, `action`, `auth google`, `doctor`)."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import http.client
import json
import os
from pathlib import Path
import shutil
import stat
import sys
from typing import Any, Callable, Sequence
import urllib.error
import urllib.request

from phonebox_tasks.action import run_action
from phonebox_tasks.config import AppConfig, ConfigError, load_config, resolve_config_path
from phonebox_tasks.connectors.google_tasks import GOOGLE_TASKS_SCOPES
from phonebox_tasks.log_utils import redact_secrets
from phonebox_tasks.payload import _base_url
from phonebox_tasks.state import write_text_atomic
from phonebox_tasks.sync import run_sync

REQUIRED_SHORTCUT_IDS = ("abrir-tarefa", "concluir-tarefa")
OPTIONAL_SHORTCUT_IDS = ("reordenar-categoria",)
DOCTOR_HTTP_TIMEOUT_S = 3


@dataclass(frozen=True)
class CheckResult:
    name: str
    status: str  # "OK" | "WARN" | "FAIL"
    detail: str


def _default_phonebox_config_path() -> Path:
    xdg = os.environ.get("XDG_CONFIG_HOME", "").strip()
    base = Path(xdg).expanduser() if xdg else Path.home() / ".config"
    return base / "PhoneBox" / "config.json"


def _check_file_mode(path: Path, label: str, *, required: bool) -> CheckResult:
    if not path.exists():
        if required:
            return CheckResult(label, "FAIL", f"Arquivo ausente: {path}")
        return CheckResult(label, "WARN", f"Arquivo ainda não existe: {path}")
    mode = stat.S_IMODE(path.stat().st_mode)
    if mode & 0o077:
        return CheckResult(
            label,
            "FAIL",
            f"Permissão insegura ({mode:04o}) em {path}; rode chmod 600.",
        )
    return CheckResult(label, "OK", f"{path} ({mode:04o})")


def _check_dir_mode(path: Path, label: str) -> CheckResult:
    if not path.exists():
        return CheckResult(label, "WARN", f"Diretório ainda não criado: {path}")
    mode = stat.S_IMODE(path.stat().st_mode)
    if mode & 0o077:
        return CheckResult(
            label,
            "FAIL",
            f"Permissão insegura ({mode:04o}) em {path}; rode chmod 700.",
        )
    return CheckResult(label, "OK", f"{path} ({mode:04o})")


def _check_phonebox_reachable(
    config: AppConfig, *, opener: Callable[..., Any] = urllib.request.urlopen
) -> CheckResult:
    url = f"{_base_url(config.phonebox)}/api/push"
    req = urllib.request.Request(url, method="GET")
    try:
        with opener(req, timeout=DOCTOR_HTTP_TIMEOUT_S) as resp:
            resp.read()
        return CheckResult("phonebox_api", "OK", f"Acessível em {url}")
    except (
        urllib.error.HTTPError,
        urllib.error.URLError,
        http.client.HTTPException,
        TimeoutError,
        OSError,
    ) as exc:
        return CheckResult(
            "phonebox_api",
            "FAIL",
            f"PhoneBox inacessível em {url}: {redact_secrets(str(exc))}",
        )


def _is_valid_value_shortcut(sc: dict[str, Any]) -> bool:
    cmd = str(sc.get("cmd") or "").strip()
    args_str = str(sc.get("args") or "")
    val = sc.get("value")
    return not (
        not cmd
        or " " in cmd
        or sc.get("toggle") is True
        or "{value}" not in args_str.split()
        or not isinstance(val, dict)
    )


def _check_phonebox_shortcuts(pb_config_path: Path) -> CheckResult:
    if not pb_config_path.is_file():
        return CheckResult(
            "phonebox_shortcuts",
            "FAIL",
            f"Config do PhoneBox não encontrada em {pb_config_path}",
        )
    try:
        raw = json.loads(pb_config_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return CheckResult("phonebox_shortcuts", "FAIL", f"Erro ao ler {pb_config_path}: {exc}")

    shortcuts = raw.get("shortcuts") if isinstance(raw, dict) else None
    if not isinstance(shortcuts, list):
        return CheckResult("phonebox_shortcuts", "FAIL", "Lista 'shortcuts' ausente no PhoneBox.")

    by_id = {
        str(s.get("id")): s
        for s in shortcuts
        if isinstance(s, dict) and s.get("id")
    }
    missing = [sid for sid in REQUIRED_SHORTCUT_IDS if sid not in by_id]
    if missing:
        return CheckResult(
            "phonebox_shortcuts",
            "FAIL",
            f"Shortcuts ausentes no PhoneBox: {', '.join(missing)}",
        )

    bad = [sid for sid in REQUIRED_SHORTCUT_IDS if not _is_valid_value_shortcut(by_id[sid])]
    if bad:
        return CheckResult(
            "phonebox_shortcuts",
            "FAIL",
            f"Shortcuts mal configurados (separe cmd/args e defina value): {', '.join(bad)}",
        )

    opt_missing = [sid for sid in OPTIONAL_SHORTCUT_IDS if sid not in by_id]
    if opt_missing:
        return CheckResult(
            "phonebox_shortcuts",
            "WARN",
            f"abrir-tarefa e concluir-tarefa OK; shortcut opcional ausente: {', '.join(opt_missing)}",
        )

    opt_bad = [sid for sid in OPTIONAL_SHORTCUT_IDS if not _is_valid_value_shortcut(by_id[sid])]
    if opt_bad:
        return CheckResult(
            "phonebox_shortcuts",
            "WARN",
            f"abrir-tarefa e concluir-tarefa OK; shortcut opcional mal configurado: {', '.join(opt_bad)}",
        )

    return CheckResult(
        "phonebox_shortcuts",
        "OK",
        "abrir-tarefa, concluir-tarefa e reordenar-categoria configurados",
    )


def run_doctor(
    *,
    config_path: str | None = None,
    phonebox_config_path: Path | None = None,
    opener: Callable[..., Any] = urllib.request.urlopen,
    which_fn: Callable[[str], str | None] = shutil.which,
    env: dict[str, str] | None = None,
) -> list[CheckResult]:
    """Executa diagnósticos de ambiente, permissões, conectores e PhoneBox."""
    environ = os.environ if env is None else env
    checks: list[CheckResult] = []

    py_ok = sys.version_info >= (3, 10)
    checks.append(
        CheckResult(
            "python",
            "OK" if py_ok else "FAIL",
            f"Python {sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
        )
    )

    resolved_cfg = resolve_config_path(config_path)
    checks.append(_check_dir_mode(resolved_cfg.parent, "config_dir"))
    checks.append(_check_file_mode(resolved_cfg, "config_json", required=True))

    try:
        cfg = load_config(config_path)
        checks.append(CheckResult("config_schema", "OK", "config.json válido"))
    except ConfigError as exc:
        checks.append(CheckResult("config_schema", "FAIL", redact_secrets(str(exc))))
        return checks

    checks.append(_check_dir_mode(cfg.state_dir, "state_dir"))
    checks.append(_check_file_mode(cfg.state_dir / "state.json", "state_json", required=False))

    if cfg.azure.enabled:
        az_bin = which_fn(cfg.azure.cli_path)
        checks.append(
            CheckResult(
                "azure_cli",
                "OK" if az_bin else "FAIL",
                f"Encontrado: {az_bin}" if az_bin else f"Binário '{cfg.azure.cli_path}' não encontrado no PATH",
            )
        )

    if cfg.google.enabled:
        checks.append(_check_file_mode(cfg.google.credentials_path, "google_credentials", required=True))
        checks.append(_check_file_mode(cfg.google.token_path, "google_token", required=True))

    has_display = bool(environ.get("DISPLAY") or environ.get("WAYLAND_DISPLAY"))
    has_dbus = bool(environ.get("DBUS_SESSION_BUS_ADDRESS"))
    has_path = bool(environ.get("PATH"))
    has_xdg_open = bool(which_fn("xdg-open"))
    missing_env = []
    if not has_display:
        missing_env.append("DISPLAY/WAYLAND_DISPLAY")
    if not has_dbus:
        missing_env.append("DBUS_SESSION_BUS_ADDRESS")
    if not has_path:
        missing_env.append("PATH")
    if not has_xdg_open:
        missing_env.append("xdg-open")
    checks.append(
        CheckResult(
            "graphical_session",
            "OK" if not missing_env else "FAIL",
            "Sessão gráfica e xdg-open disponíveis"
            if not missing_env
            else f"Ausentes na sessão: {', '.join(missing_env)}",
        )
    )

    checks.append(_check_phonebox_reachable(cfg, opener=opener))
    pb_cfg = phonebox_config_path or _default_phonebox_config_path()
    checks.append(_check_phonebox_shortcuts(pb_cfg))

    return checks


def run_auth_google(
    config: AppConfig,
    *,
    flow_factory: Callable[[str, list[str]], Any] | None = None,
) -> Path:
    """Executa InstalledAppFlow interativo e grava token.json atomicamente (0600)."""
    cred_path = config.google.credentials_path
    if not cred_path.is_file():
        raise ConfigError(
            f"credentials.json não encontrado em {cred_path}. "
            "Siga docs/google-oauth-setup.md para baixá-lo."
        )

    if flow_factory is None:
        from google_auth_oauthlib.flow import InstalledAppFlow

        flow_factory = InstalledAppFlow.from_client_secrets_file

    flow = flow_factory(str(cred_path), list(GOOGLE_TASKS_SCOPES))
    creds = flow.run_local_server(port=0)
    write_text_atomic(config.google.token_path, creds.to_json())
    return config.google.token_path


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="phonebox-tasks",
        description="Ponte local Linux para o Remote Tasks Widget no PhoneBox.",
    )
    parser.add_argument("--config", default=None, help="Caminho explícito para config.json")
    sub = parser.add_subparsers(dest="command", required=True)

    p_sync = sub.add_parser("sync", help="Coleta tarefas e envia push ao PhoneBox")
    p_sync.add_argument("--dry-run", action="store_true", help="Simula sync sem salvar ou enviar HTTP")

    p_act = sub.add_parser("action", help="Executa ação open, done ou reorder")
    p_act.add_argument("verb", choices=["open", "done", "reorder"], help="Ação a executar")
    p_act.add_argument("seq_id", help="Identificador numérico seq_id (0..999999) ou código reorder")

    p_auth = sub.add_parser("auth", help="Autenticação interativa de conectores")
    auth_sub = p_auth.add_subparsers(dest="provider", required=True)
    auth_sub.add_parser("google", help="Autentica Google Tarefas via OAuth2 Desktop")

    p_doc = sub.add_parser("doctor", help="Verifica ambiente, permissões, PhoneBox e shortcuts")
    p_doc.add_argument(
        "--phonebox-config",
        default=None,
        help="Caminho alternativo para ~/.config/PhoneBox/config.json",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.command == "doctor":
        pb_path = Path(args.phonebox_config).expanduser() if args.phonebox_config else None
        checks = run_doctor(config_path=args.config, phonebox_config_path=pb_path)
        has_fail = False
        for c in checks:
            print(f"[{c.status}] {c.name}: {c.detail}")
            if c.status == "FAIL":
                has_fail = True
        return 1 if has_fail else 0

    try:
        cfg = load_config(args.config)
    except ConfigError as exc:
        print(f"Erro de configuração: {redact_secrets(str(exc))}", file=sys.stderr)
        return 2

    if args.command == "sync":
        res = run_sync(cfg, dry_run=args.dry_run)
        print(
            json.dumps(
                {
                    "items": len(res["payload"]["items"]),
                    "payload_bytes": res["payload_bytes"],
                    "push_ok": res["push_ok"],
                    "dry_run": args.dry_run,
                    "duration_ms": res["duration_ms"],
                },
                ensure_ascii=False,
            )
        )
        return 0 if (args.dry_run or res["push_ok"]) else 1

    if args.command == "action":
        return run_action(cfg, args.verb, args.seq_id)

    if args.command == "auth" and args.provider == "google":
        try:
            saved_path = run_auth_google(cfg)
            print(f"Token OAuth salvo com permissão 0600 em: {saved_path}")
            return 0
        except Exception as exc:
            print(f"Erro: {redact_secrets(str(exc))}", file=sys.stderr)
            return 1

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
